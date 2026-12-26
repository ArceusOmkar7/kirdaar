import pytest

from kirdaar.book import BOOKS

if not (BOOKS / "dracula.epub").exists():
    pytest.skip("run: python -m kirdaar.fetch dracula", allow_module_level=True)

from fastapi.testclient import TestClient

from kirdaar import server
from kirdaar.sarvam import SarvamError
from kirdaar.talk import LONGEST, shorten


class Fake:
    spoken = []

    def chat(self, messages): return "I am here."
    def yes_no(self, state, questions, choose=None): return {k: 0.0 for k in questions}
    def listen(self, audio, language, names): return "नमस्ते"
    def speak(self, text, language, voice): return b"mp3"
    def speak_stream(self, text, language, voice):
        self.spoken.append((text, language, voice["speaker"]))
        yield b"so"
        yield b"und!"


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setattr(server, "_client", Fake())
    return TestClient(server.app)


def begin(web, **kw):
    r = web.post("/api/conversations", json={"book": "dracula", "character": "mina", "chapter": 8, "language": "hi"} | kw)
    return r


def test_a_spoken_turn(web):
    started = begin(web).json()
    assert started["name"] == "Mina Murray"
    assert started["opening"]["turn"] == 0 and "जोनाथन" in started["opening"]["text"]
    base = f"/api/conversations/{started['id']}"
    assert web.post(f"{base}/listen", content=b"sound").json() == {"text": "नमस्ते"}
    assert web.post(f"{base}/say", json={"text": "hello"}).json() == {"text": "I am here.", "turn": 1}
    assert web.get(f"{base}/voice/1").content == web.get(f"{base}/voice/1").content == b"sound!"
    assert Fake.spoken.count(("I am here.", "hi", "ritu_hi_customer_warm")) == 1
    assert web.get(f"{base}/voice/0").content == b"sound!"
    r = web.get(f"{base}/audio/1")
    assert r.content == b"mp3" and r.headers["content-type"] == "audio/mpeg"
    assert web.get(f"{base}/voice/2").status_code == web.get(f"{base}/audio/2").status_code == 404


def test_interrupting(web):
    sid = begin(web).json()["id"]
    talk = server.session(sid).talk
    web.post(f"/api/conversations/{sid}/say", json={"text": "hello"})
    web.post(f"/api/conversations/{sid}/say", json={"text": "wait", "heard": 5})
    assert [m["content"] for m in talk.history[-4:]] == ["hello", "I am", "wait", "I am here."]
    assert web.post(f"/api/conversations/{sid}/say", json={"text": "x", "heard": -1}).status_code == 422


def test_a_voice_that_fails_can_be_asked_for_again(web, monkeypatch):
    def broken(*a):
        raise RuntimeError("secret detail")
        yield
    good = Fake.speak_stream
    monkeypatch.setattr(Fake, "speak_stream", broken)
    base = f"/api/conversations/{begin(web).json()['id']}"
    r = web.get(f"{base}/voice/0")
    assert r.status_code == 502 and "secret" not in r.text
    monkeypatch.setattr(Fake, "speak_stream", good)
    assert web.get(f"{base}/voice/0").content == b"sound!"


def test_running_out_of_credits_is_explained(web, monkeypatch):
    base = f"/api/conversations/{begin(web).json()['id']}"

    def broke(*a): raise SarvamError("/v2/chat/completions", 402, "secret detail")
    monkeypatch.setattr(Fake, "chat", broke)
    r = web.post(f"{base}/say", json={"text": "hello"})
    assert r.status_code == 503 and "come back later" in r.text and "secret" not in r.text


def test_bad_requests(web):
    assert begin(web, chapter=4).status_code == 422
    assert begin(web, character="lucy").status_code == 422
    assert begin(web, language="fr").status_code == 422
    base = f"/api/conversations/{begin(web).json()['id']}"
    assert web.post(f"{base}/listen", content=b"").status_code == 422
    assert web.post(f"{base}/listen", content=b"x" * (server.MAX_AUDIO + 1)).status_code == 413
    assert web.post(f"{base}/say", json={"text": "x" * 601}).status_code == 422
    assert web.post("/api/conversations/nope/say", json={"text": "x"}).status_code == 404


def test_failures_hide_details(web, monkeypatch):
    base = f"/api/conversations/{begin(web).json()['id']}"

    def broken(*a): raise RuntimeError("secret detail")
    monkeypatch.setattr(Fake, "listen", broken)
    r = web.post(f"{base}/listen", content=b"x")
    assert r.status_code == 502 and "secret" not in r.text


def test_reading_has_no_spoilers(web):
    assert "Mina" not in web.get("/api/books").text
    assert [p["id"] for p in web.get("/api/books/dracula/chapters/4").json()["people"]] == ["jonathan"]
    eight = web.get("/api/books/dracula/chapters/8").json()
    assert [p["name"] for p in eight["people"]] == ["Jonathan Harker", "Mina Murray"]
    assert len(eight["segments"]) == 6
    assert [p["id"] for p in web.get("/api/books/dracula/chapters/27").json()["people"]] == ["jonathan", "mina"]
    assert web.get("/api/books/dracula/chapters/28").status_code == 404


def test_long_replies_end_on_a_sentence():
    assert shorten("Short.") == "Short."
    assert shorten("यह एक वाक्य है। " * 60).endswith("।")
    assert len(shorten("word " * 400)) <= LONGEST + 1


def test_two_books_on_the_shelf(web):
    shelf = {b["id"]: b for b in web.get("/api/books").json()}
    assert set(shelf) == {"dracula", "crime"} and len(shelf["crime"]["labels"]) == 41
    assert web.get("/api/books/nope/chapters/1").status_code == 404
    seven = web.get("/api/books/crime/chapters/7").json()
    assert [p["name"] for p in seven["people"]] == ["Raskolnikov"]
    r = web.post("/api/conversations", json={"book": "crime", "character": "razumihin", "chapter": 10, "language": "hi"})
    assert r.json()["name"] == "Razumihin" and "सूप" in r.json()["opening"]["text"]


def test_where_were_we(web, monkeypatch):
    server._retold.clear()
    told = []
    def chat(messages):
        told.append(messages[-1]["content"])
        return "I went to the cliff for Lucy. What did I put around her?" if "Where were we?" in told[-1] else "Yes! My shawl."
    monkeypatch.setattr(server._client, "chat", chat, raising=False)
    monkeypatch.setattr(server._client, "yes_no", lambda state, questions, choose=None: {k: .9 if k in ("recall", "known") else 0 for k in questions}, raising=False)
    first = begin(web, recap=True, language="en").json()
    assert first["opening"]["text"].startswith("I went to the cliff") and "Lucy" in told[0] and first["recap"]
    talk = server.session(first["id"]).talk
    assert [m["role"] for m in talk.history] == ["user", "assistant"] and talk.asked
    base = f"/api/conversations/{first['id']}"
    web.post(f"{base}/say", json={"text": "a shawl"})
    web.post(f"{base}/say", json={"text": "and then?"})
    assert "you asked the stranger whether they remember" in told[1] and "you asked the stranger whether" not in told[2]
    for _ in range(4):
        begin(web, recap=True, language="en")
    assert sum("Where were we?" in t for t in told) == 3  # three versions are kept, then used again


def test_a_retelling_that_gives_too_much_away_is_not_used(web, monkeypatch):
    server._retold.clear()
    monkeypatch.setattr(server._client, "chat", lambda m: "She dies. Do you remember?", raising=False)
    monkeypatch.setattr(server._client, "yes_no", lambda state, questions, choose=None: {k: 0.9 for k in questions}, raising=False)
    r = begin(web, recap=True).json()
    assert "जोनाथन" in r["opening"]["text"] and not server._retold and not r["recap"]


def test_a_poor_question_is_asked_again(web, monkeypatch):
    server._retold.clear()
    drafts = iter(["I walked. How did you like it?", "I walked. Do you remember what I found?"])
    monkeypatch.setattr(server._client, "chat", lambda m: next(drafts), raising=False)
    monkeypatch.setattr(server._client, "yes_no", lambda state, questions, choose=None: {
        k: .9 if k == "known" or k == "recall" and "remember" in state["character_reply"] else 0 for k in questions}, raising=False)
    assert begin(web, recap=True, language="en").json()["opening"]["text"].endswith("what I found?")


def test_someone_with_a_secret_is_not_handed_the_scene_again(web):
    from kirdaar.shelf import open_book
    from kirdaar.talk import Conversation
    if not (BOOKS / "crime.epub").exists():
        pytest.skip("run: python -m kirdaar.fetch crime")
    talk = Conversation(open_book("crime"), Fake(), "rodion_romanovitch_raskolnikov", 7)
    talk.retold("I was out. Do you remember who shouted?", "afraid", "the whole scene")
    assert talk.secrets and talk.reminded and not talk.asked
    plain = Conversation(open_book("dracula"), Fake(), "mina", 8)
    plain.retold("I was out. Do you remember who shouted?", "calm", "the whole scene")
    assert plain.asked == "the whole scene"


def test_a_sentence_in_the_readers_language(web, monkeypatch):
    server._translated.clear(); server._used.clear()
    asked = []
    monkeypatch.setattr(server._client, "translate", lambda text, language: asked.append((text, language)) or "নমস্কার", raising=False)
    ask = lambda **kw: web.post("/api/translate", json={"text": "I am  here.", "language": "bn"} | kw)
    assert ask().json() == ask().json() == {"text": "নমস্কার"} and asked == [("I am here.", "bn")]  # the second is remembered
    assert ask(language="en").status_code == ask(language="xx").status_code == ask(text="x" * 901).status_code == 422
    assert [ask(text=f"Line {i}.").status_code for i in range(60)][-2:] == [200, 429]
