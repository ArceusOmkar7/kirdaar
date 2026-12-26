"""Books readers add: reading files, sorting people, and the limits. Nothing here calls Sarvam."""
import io
import itertools
import json
import re
import xml.etree.ElementTree as ET
import zipfile

import pytest
from fastapi.testclient import TestClient

from kirdaar import art, own, server
from kirdaar.book import BOOKS
from kirdaar.talk import Conversation


def test_every_choice_draws_a_sound_picture():
    for options, draw in ((art.SCENE, art.scene), (art.PERSON, art.person)):
        for key, values in options.items():
            for v in values:
                ET.fromstring(draw({key: v}))
    assert art.tidy({"look": "<script>", "ground": 7}, art.SCENE)["look"] == "moonlit"
    assert "script" not in art.scene({"look": "<script>"}, "<script>") and art.tidy("nonsense", art.PERSON)["age"] == "child"


@pytest.mark.parametrize("name, chapters, second", [("dracula", 27, "Chapter 2"), ("crime", 41, "Part I, chapter 2")])
def test_reading_a_file(name, chapters, second):
    if not (BOOKS / f"{name}.epub").exists():
        pytest.skip("needs the books")
    b = own.read((BOOKS / f"{name}.epub").read_bytes(), "x.epub")
    assert len(b["chapters"]) == chapters and b["chapters"][1]["label"] == second and b["english"] and b["sure"]


def test_files_that_cannot_be_used_say_why():
    locked = io.BytesIO()
    with zipfile.ZipFile(locked, "w") as z:
        z.writestr("META-INF/encryption.xml", "<encryption/>")
    for data, words in ((b"%PDF-1.7", "isn't an EPUB"), (b"PK broken", "couldn't be read"), (locked.getvalue(), "locked")):
        with pytest.raises(own.Trouble, match=words):
            own.read(data, "x")


def test_who_tells_it_and_who_is_who():
    assert own._says_i("I went home. My heart was heavy, and I slept. " * 20)
    assert not own._says_i("“I am going home,” said he. “My heart is heavy.” She laughed at him. " * 20)
    assert own._clash(["Mr. Heathcliff"], ["Mrs. Heathcliff"]) and not own._clash(["Heathcliff"], ["Mr. Heathcliff"])
    assert own._sentences("You saw Mrs. Long. You left.") == ["You saw Mrs. Long.", "You left."]
    assert [own._number(n) for n in ("iv", "XLIX", "12")] == [4, 49, 12]


STORY = [f"Anna walked into the kitchen with Boris, and they looked at the {w} on the table together for a long while." for w in ("bread", "lamp", "letter", "knife", "clock")] * 3 + [
    "“I will not leave this house,” said Anna, “not for you and not for anyone, though I am tired and the winter is long and there is nothing left to eat.”"] * 4 + [
    "Boris thought of the money he had hidden, and said nothing."]


class Fake:
    """Answers in the right shape. Anna and Boris are always there; Boris's thought is only his."""
    def _post(self, path, body=None, **_):
        if path == "/v2/systemone":
            answers = {}
            for k, q in body["questions"].items():
                if q["type"] == "choice":
                    options = list(q["criteria"])
                    pick = "boris" if k == f"{len(STORY)}.mind" else "anna" if k.endswith(".speaks") and 15 < int(k.split(".")[0]) < 20 else options[0]
                    answers[k] = {"type": "choice", "choice": pick, "probabilities": {o: float(o == pick) for o in options}}
                else:
                    yes = "bodily there" in q["instructions"] or "support" in q["instructions"] or "good grounds" in q["instructions"]
                    answers[k] = {"type": "noul", "noul": .95 if yes else .02}
            return {"answers": answers}
        said = body["messages"][-1]["content"]
        if "response_format" not in body:
            names = re.findall(r"^- (.+?) \(\d+\):", said, re.M)
            text = "\n".join(f"{n} | {n} | {'woman' if n in ('Anna', 'Clara') else 'man'}" for n in names)
        else:
            def fill(schema, key=""):
                if schema["type"] == "object":
                    return {k: fill(v, k) for k, v in schema["properties"].items()}
                if schema["type"] == "array":
                    return [{"text": "Anna sells the house"}] if key == "facts" else ["You live in the old house."]
                return "I have been looking at that letter all evening."
            text = json.dumps(fill(body["response_format"]["json_schema"]["schema"]))
        return {"choices": [{"message": {"content": text}}], "usage": {}}

    def chat(self, messages, max_tokens=700):
        return self._post("chat", {"messages": messages})["choices"][0]["message"]["content"]


def test_a_chapter_is_got_ready_and_can_be_talked_about(monkeypatch):
    monkeypatch.setattr(own, "KNOWN", 100)
    steps = []
    state = own.prepare(Fake(), "The House", "Nobody", 1, STORY, None, steps.append)
    assert set(state["people"]) == {"anna"} and state["prepared"] == 1 and len(steps) == 4
    assert state["people"]["anna"]["openings"]["1"]["en"].startswith("I have been looking")
    ET.fromstring(state["people"]["anna"]["portrait"])
    with pytest.raises(own.Trouble):
        own.prepare(Fake(), "The House", "Nobody", 3, STORY, state)
    book = own.OwnBook("The House", [STORY], json.loads(json.dumps(state)))
    known = "\n".join(p for s in book.known("anna", 1) for p in s.paragraphs)
    assert "letter on the table" in known and "money he had hidden" not in known
    talk = Conversation(book, None, "anna", 1, "hi")
    assert "Anna sells the house" in str(talk.forbidden) and "sells the house" not in talk.system


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setattr(server, "_client", Fake())
    monkeypatch.setattr(server, "_used", {})
    return TestClient(server.app)


def test_limits_and_jobs(web, monkeypatch):
    monkeypatch.setattr(own, "prepare", lambda *a: {"prepared": 1})
    ask = lambda who: web.post("/api/own/chapters", json={"title": "T", "number": 1, "paragraphs": ["x"]}, headers={"x-forwarded-for": who})
    jobs = [ask("1.1.1.1") for _ in range(server.CHAPTERS_EACH)]
    assert ask("1.1.1.1").status_code == 429 and ask("2.2.2.2").status_code == 200
    for _ in itertools.repeat(0, 100):
        j = web.get(f"/api/own/jobs/{jobs[0].json()['job']}").json()
        if j["done"]:
            break
    assert j["state"] == {"prepared": 1} and web.get("/api/own/jobs/none").status_code == 404


def test_bad_requests_are_refused_politely(web):
    assert web.post("/api/own/read?name=a.pdf", content=b"%PDF").status_code == 422
    assert web.post("/api/own/read", content=b"PK", headers={"content-length": str(own.LARGEST + 1)}).status_code == 413
    r = web.post("/api/own/conversations", json={"title": "T", "character": "x", "chapter": 1, "language": "en", "chapters": [["a"]], "state": {"units": 3}})
    assert r.status_code == 422 and "add it again" in r.json()["detail"]


def test_one_broken_answer_does_not_sink_the_chapter(monkeypatch):
    monkeypatch.setattr(own, "KNOWN", 100)

    class Rambling(Fake):
        def _post(self, path, body=None, **kw):
            data = super()._post(path, body, **kw)
            name = (body or {}).get("response_format", {}).get("json_schema", {}).get("name")
            self.tries = getattr(self, "tries", []) + [name]
            if name == "moment" or name == "profile" and self.tries.count("profile") == 1:
                data["choices"][0]["message"]["content"] = '{"situation": "You are' + "\\n" * 50
            return data
    fake = Rambling()
    state = own.prepare(fake, "The House", "Nobody", 1, STORY, None)
    assert fake.tries.count("profile") == 2 and fake.tries.count("moment") == 3
    assert state["people"]["anna"]["openings"]["1"] == own.HELLO
    assert own.OwnBook("The House", [STORY], state).situation("anna", 1) == "You are Anna."


def test_spectacles_need_a_word_in_the_text():
    choice = {"head": "top hat", "thing": "glasses", "hair": "bun"}
    assert own._dressed(choice, ["He sat down."])["head"] == "none" and own._dressed(choice, ["He sat down."])["thing"] == "none"
    assert own._dressed(choice, ["He took off his hat and his spectacles."]) == art.tidy(choice, art.PERSON)


def test_what_is_already_told_stops_being_a_spoiler(monkeypatch):
    monkeypatch.setattr(own, "KNOWN", 100)

    class Told(Fake):
        def _post(self, path, body=None, **kw):
            data = super()._post(path, body, **kw)
            for k, q in ((body or {}).get("questions") or {}).items():
                if "already tell this" in q["instructions"]:
                    data["answers"][k]["noul"] = .6
            return data
    state = own.prepare(Told(), "The House", "Nobody", 1, STORY, None)
    assert state["facts"][0]["reader"] == 1 and state["facts"][0]["knows"] == {"anna": 1} and state["facts"][0]["limit"] == own.GUESSED
    assert own.OwnBook("The House", [STORY], state).forbidden("anna", 1) == []
    assert f"NOTES = {own.VERSION};" in open("web/app.js", encoding="utf-8").read()


def test_chapters_written_as_plain_lines():
    from kirdaar.epub import Block
    said = "She went out into the garden and looked at the sky for a long time. " * 5
    lines = ["Table of Contents", "Chapter One", "Chapter Two", "PROLOGUE", "Anna Berg’s Diary", said, "PART ONE", "A motto.", "CHAPTER ONE", "Boris’s Letters", said, "He read Anna’s letters.", "7", said,
             "CHAPTER TWENTY-TWO", said, "Anna Berg’s Diary", said, "EPILOGUE", said, "Acknowledgments", said]
    got = own._by_lines([Block("p", "", t) for t in lines])
    assert [s.title for s in got] == ["Prologue: Anna Berg’s Diary", "Part One, chapter 1: Boris’s Letters", "Part One, chapter 22", "Anna Berg’s Diary", "Epilogue"]
    assert got[1].paragraphs == ["A motto.", said, "He read Anna’s letters.", "7", said]


def test_a_nameless_narrator_is_redrawn_once_named(monkeypatch):
    monkeypatch.setattr(own, "KNOWN", 100)
    mine = [f"I walked into the kitchen with Boris, and I looked at my {w} on the table for a long while." for w in ("bread", "lamp", "letter", "knife", "clock")] * 4

    class Teller(Fake):
        named = False

        def _post(self, path, body=None, **kw):
            data = super()._post(path, body, **kw)
            for k, q in ((body or {}).get("questions") or {}).items():
                if "that tells this chapter" in q["instructions"]:
                    data["answers"][k]["probabilities"] = {o: float(o == ("clara" if self.named else "nobody_named")) for o in q["criteria"]}
                if "more likely a man" in q["instructions"]:
                    data["answers"][k]["probabilities"] = {"man": 0, "woman": float(self.named), "unknown": float(not self.named)}
            return data
    fake = Teller()
    first = own.prepare(fake, "The House", "Nobody", 1, mine, None)
    assert set(first["people"]) == {"narrator_1"} and first["people"]["narrator_1"]["gender"] == "a person"
    fake.named = True
    second = own.prepare(fake, "The House", "Nobody", 2, [*mine, "Boris told Clara to come here, and then he asked Clara to sit down."], first)
    assert set(second["people"]) == {"clara"} and second["people"]["clara"]["gender"] == "a woman" and second["people"]["clara"]["from_chapter"] == 1
    assert second["cast"]["clara"]["knows"]["1.1"] == 1
    diary = own.prepare(fake, "The House", "Nobody", 2, mine, first, heading="Ruth Vane’s Diary")  # a heading names another "I"
    assert diary["cast"]["ruth_vane"]["tells"] and "1.1" not in diary["cast"]["ruth_vane"]["knows"] and "narrator_1" in diary["people"]


def test_names_from_elsewhere_are_thrown_out():
    text = "I went to the Grove and met Yuri at the desk."
    assert own._unheard("You are, as ever, Theo Faber.", text, ["The narrator"]) and not own._unheard("You have just met Yuri at the Grove.", text, [])
    assert own._strangers(["Anne Frank"], ["Alicia Berenson", "Alicia"]) and not own._strangers(["Lizzy"], ["Elizabeth Bennet"])


def test_a_name_given_in_capitals_or_in_passing():
    text = "MY NAME IS JOHN CARVER. I’m thirty. “Sit down, Peter,” she said. “Well, John, what now?” I’m Sorry. London, Paris."
    assert own._called(text, {})[0] == "John Carver" and "Peter" in own._called(text, {})
    known = {"john_carver": own._nobody("John Carver", 1)}
    assert "John" not in own._called(text, known) and "Peter" in own._called(text, known)


def test_visitors_behind_cloudflare_are_told_apart():
    from types import SimpleNamespace
    from kirdaar.server import visitor
    seen = lambda near, says=None: visitor(SimpleNamespace(client=None, headers={"x-forwarded-for": near} | ({"cf-connecting-ip": says} if says else {})))
    assert seen("172.67.199.103", "49.36.1.2") == "49.36.1.2" and seen("172.67.199.103") == "172.67.199.103"
    assert seen("8.8.8.8", "49.36.1.2") == "8.8.8.8"  # anyone can write that header; only Cloudflare is believed
