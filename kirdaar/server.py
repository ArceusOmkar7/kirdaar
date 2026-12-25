"""Web server: uvicorn kirdaar.server:app

Conversations live in memory, so run a single worker. A restart ends them.
"""
import os
import secrets
import threading
from collections import OrderedDict
from collections.abc import Iterator
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .book import Book
from .meter import Daily
from .sarvam import NO_CREDITS, Sarvam
from .shelf import SHELF, labels, open_book
from .talk import LANGUAGES, Conversation

MAX_AUDIO = 3_000_000  # bytes; 30 seconds of browser audio is far smaller
MAX_TURNS = 40
MAX_OPEN = 300

app = FastAPI(title="Kirdaar")
books = {slug: open_book(slug) for slug in SHELF}
_client: Sarvam | None = None
_open: OrderedDict[str, "Session"] = OrderedDict()
_guard = threading.Lock()


class Voice:
    """A reply being spoken. It starts at once, so the sound is on its way before the browser asks."""
    def __init__(self, sound: Iterator[bytes]):
        self.chunks: list[bytes] = []
        self.done, self.error, self.news = False, None, threading.Condition()
        threading.Thread(target=self._fill, args=(sound,), daemon=True).start()

    def _fill(self, sound):
        error = None
        try:
            for chunk in sound:
                with self.news:
                    self.chunks.append(chunk)
                    self.news.notify_all()
        except Exception as e:
            error = e
        with self.news:
            self.done, self.error = True, error or (None if self.chunks else RuntimeError("no sound"))
            self.news.notify_all()

    def __iter__(self):
        i = 0
        while True:
            with self.news:
                self.news.wait_for(lambda: i < len(self.chunks) or self.done)
                if i == len(self.chunks):
                    if self.error:
                        raise self.error
                    return
                chunk = self.chunks[i]
            yield chunk
            i += 1


class Session:
    def __init__(self, talk: Conversation):
        self.talk, self.lock = talk, threading.Lock()
        self.replies: list[str] = []
        self.voice: Voice | None = None  # of the latest reply only; sound takes a lot of memory
        self.add(talk.opening, talk.voiced(talk.opening))

    def add(self, text: str, sound: Iterator[bytes]) -> dict:
        self.replies.append(text)
        self.voice = Voice(sound)
        return {"text": text, "turn": len(self.replies) - 1}


class Start(BaseModel):
    book: str
    character: str
    chapter: int
    language: str


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    heard: int | None = Field(None, ge=0)  # set if the last reply was cut off: characters spoken by then


def client() -> Sarvam:
    global _client
    if _client is None:
        most = os.environ.get("KIRDAAR_DAILY_RUPEES")
        _client = Daily(float(most)) if most else Sarvam()
    return _client


def session(sid: str) -> Session:
    with _guard:
        if sid not in _open:
            raise HTTPException(404, "This conversation has ended. Start a new one.")
        _open.move_to_end(sid)
        return _open[sid]


def ask(call, *args):
    """Run a Sarvam call; log the details here and keep them from the browser."""
    try:
        return call(*args)
    except Exception as e:
        print(f"Sarvam call failed: {e}", flush=True)
        if getattr(e, "status", None) == NO_CREDITS:
            raise HTTPException(503, "Everyone in the story is resting: this app has used up its "
                                     "conversations for now. You can keep reading. Please come back later.") from e
        raise HTTPException(502, "Couldn't reach them just now. Try again.") from e


@app.get("/api/health")
def health():
    return {"ok": True}


def find(slug: str) -> Book:
    if slug not in books:
        raise HTTPException(404, "No such book")
    return books[slug]


def about(slug: str) -> dict:
    book = books[slug]
    c = book.config
    return {"id": slug, "title": c["title"], "author": c["author"], "content_note": c["content_note"],
            "about": c.get("about", ""), "labels": labels(book), "last_talk": c["last_supported_chapter"]}


@app.get("/api/books")
def shelf():
    return [about(slug) for slug in books]


@app.get("/api/books/{slug}/chapters/{number}")
def chapter(slug: str, number: int):
    """One chapter's text, and who is waiting at the end of it."""
    book = find(slug)
    if not 1 <= number <= len(labels(book)):
        raise HTTPException(404, "No such chapter")
    return {"number": number, "segments": book.reading(number), "people": book.people(number)}


@app.post("/api/conversations")
def start(body: Start):
    book = find(body.book)
    if body.language not in LANGUAGES:
        raise HTTPException(422, "Unknown language")
    try:
        talk = Conversation(book, client(), body.character, body.chapter, body.language)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    sid = secrets.token_urlsafe(16)
    with _guard:
        _open[sid] = Session(talk)
        while len(_open) > MAX_OPEN:
            _open.popitem(last=False)
    return {"id": sid, "name": talk.name, "opening": {"text": talk.opening, "turn": 0}}


@app.post("/api/conversations/{sid}/listen")
async def listen(sid: str, request: Request):
    """The recording is the raw request body. Returns what was heard."""
    s, audio = session(sid), bytearray()
    async for chunk in request.stream():
        audio += chunk
        if len(audio) > MAX_AUDIO:
            raise HTTPException(413, "That recording is too long.")
    if not audio:
        raise HTTPException(422, "The recording was empty.")
    text = await run_in_threadpool(ask, client().listen, bytes(audio), s.talk.language, s.talk.names)
    return {"text": text[:600]}


@app.post("/api/conversations/{sid}/say")
def say(sid: str, body: Message):
    s = session(sid)
    with s.lock:
        if len(s.replies) > MAX_TURNS:
            raise HTTPException(429, "They need to rest. Start a new conversation.")
        if body.heard is not None:
            s.talk.interrupted(body.heard)
        parts = s.talk.stream(body.text)
        return s.add(ask(next, parts).text, parts)


def reply(sid: str, turn: int) -> tuple[Session, str]:
    """Only replies already given can be spoken, so this can't be used to voice other text."""
    s = session(sid)
    if not 0 <= turn < len(s.replies):
        raise HTTPException(404, "No such reply")
    return s, s.replies[turn]


@app.get("/api/conversations/{sid}/voice/{turn}")
def voice(sid: str, turn: int):
    """The reply as it is being spoken: raw 16-bit mono samples, 24,000 a second."""
    s, text = reply(sid, turn)
    with s.lock:
        latest = turn == len(s.replies) - 1
        sound = s.voice if latest and not s.voice.error else Voice(s.talk.voiced(text))
        if latest:
            s.voice = sound
    chunks = iter(sound)
    first = ask(next, chunks)

    def rest():
        yield first
        yield from chunks
    return StreamingResponse(rest(), media_type="application/octet-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.get("/api/conversations/{sid}/audio/{turn}")
def audio(sid: str, turn: int):
    """The whole reply as one MP3, for browsers that can't play the stream."""
    s, text = reply(sid, turn)
    mp3 = ask(client().speak, text, s.talk.language, s.talk.voice_for(text))
    return Response(mp3, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=3600"})


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "web", html=True))
