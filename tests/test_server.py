import pytest

from kirdaar.book import BOOKS

if not (BOOKS / "dracula.epub").exists():
    pytest.skip("run: python -m kirdaar.fetch dracula", allow_module_level=True)

from fastapi.testclient import TestClient

from kirdaar import server
from kirdaar.talk import LONGEST, shorten, spoken_parts


class Fake:
    spoken = []

    def chat(self, messages): return "I am here."
    def yes_no(self, state, questions): return {k: 0.0 for k in questions}
    def listen(self, audio, language, names): return "नमस्ते"
    def speak(self, text, language, speaker):
        self.spoken.append((text, language, speaker))
        return b"mp3"


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setattr(server, "_client", Fake())
    return TestClient(server.app)


def begin(web, **kw):
    r = web.post("/api/conversations", json={"character": "mina", "chapter": 8, "language": "hi"} | kw)
    return r


def test_a_spoken_turn(web):
    started = begin(web).json()
    assert started["name"] == "Mina Murray"
    assert started["opening"]["turn"] == 0 and "जोनाथन" in started["opening"]["text"]
    base = f"/api/conversations/{started['id']}"
    assert web.post(f"{base}/listen", content=b"sound").json() == {"text": "नमस्ते"}
    assert web.post(f"{base}/say", json={"text": "hello"}).json() == {"text": "I am here.", "turn": 1, "parts": 1}
    r = web.get(f"{base}/audio/1/0")
    assert r.content == b"mp3" and r.headers["content-type"] == "audio/mpeg"
    assert Fake.spoken[-1] == ("I am here.", "hi", "priya")
    assert web.get(f"{base}/audio/1/1").status_code == 404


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
    assert "Mina" not in web.get("/api/book").text
    assert [p["id"] for p in web.get("/api/chapters/4").json()["people"]] == ["jonathan"]
    eight = web.get("/api/chapters/8").json()
    assert [p["name"] for p in eight["people"]] == ["Jonathan Harker", "Mina Murray"]
    assert len(eight["segments"]) == 6
    assert [p["id"] for p in web.get("/api/chapters/27").json()["people"]] == ["jonathan", "mina"]
    assert web.get("/api/chapters/28").status_code == 404


def test_long_replies_end_on_a_sentence():
    assert shorten("Short.") == "Short."
    assert shorten("यह एक वाक्य है। " * 60).endswith("।")
    assert len(shorten("word " * 400)) <= LONGEST + 1


def test_spoken_parts_keep_every_word():
    text = "मला भीती वाटते. हो. तुम्ही कोण आहात आणि मला इथून बाहेर पडायला मदत करू शकाल का? मी एकटा आहे."
    parts = spoken_parts(text)
    assert len(parts) > 1 and " ".join(parts) == text
