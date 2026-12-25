"""Web server: uvicorn kirdaar.server:app

Conversations live in memory, so run a single worker. A restart ends them.
"""
import secrets
import threading
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .book import Book
from .sarvam import Sarvam
from .talk import LANGUAGES, Conversation, spoken_parts

MAX_AUDIO = 3_000_000  # bytes; 30 seconds of browser audio is far smaller
MAX_TURNS = 40
MAX_OPEN = 300

app = FastAPI(title="Kirdaar")
book = Book("dracula")
_client: Sarvam | None = None
_open: OrderedDict[str, "Session"] = OrderedDict()
_guard = threading.Lock()


class Session:
    def __init__(self, talk: Conversation):
        self.talk, self.lock = talk, threading.Lock()
        self.replies: list[list[str]] = []  # what they said, split for speaking
        self.add(talk.opening)

    def add(self, text: str) -> dict:
        self.replies.append(spoken_parts(text))
        return {"text": text, "turn": len(self.replies) - 1, "parts": len(self.replies[-1])}


class Start(BaseModel):
    character: str
    chapter: int
    language: str


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=600)


def client() -> Sarvam:
    global _client
    if _client is None:
        _client = Sarvam()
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
        raise HTTPException(502, "Couldn't reach them just now. Try again.") from e


@app.get("/api/book")
def about():
    c = book.config
    return {"title": c["title"], "author": c["author"], "content_note": c["content_note"],
            "chapters": book.segments[-1].chapter, "last_talk": c["last_supported_chapter"]}


@app.get("/api/chapters/{number}")
def chapter(number: int):
    """One chapter's text, and who is waiting at the end of it."""
    segments = [{"title": s.title, "paragraphs": s.paragraphs}
                for s in book.segments if s.chapter == number]
    if not segments:
        raise HTTPException(404, "No such chapter")
    return {"number": number, "segments": segments, "people": book.people(number)}


@app.post("/api/conversations")
def start(body: Start):
    if body.language not in LANGUAGES:
        raise HTTPException(422, "Unknown language")
    try:
        talk = Conversation(book, client(), body.character, body.chapter, body.language)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    sid = secrets.token_urlsafe(16)
    with _guard:
        _open[sid] = Session(talk)
        opening = {"text": talk.opening, "turn": 0, "parts": len(_open[sid].replies[0])}
        while len(_open) > MAX_OPEN:
            _open.popitem(last=False)
    return {"id": sid, "name": talk.name, "opening": opening}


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
        return s.add(ask(s.talk.say, body.text).text)


@app.get("/api/conversations/{sid}/audio/{turn}/{part}")
def audio(sid: str, turn: int, part: int):
    """Speaks only replies already given, so this can't be used to voice other text."""
    s = session(sid)
    if not (0 <= turn < len(s.replies) and 0 <= part < len(s.replies[turn])):
        raise HTTPException(404, "No such reply")
    mp3 = ask(client().speak, s.replies[turn][part], s.talk.language, s.talk.speaker)
    return Response(mp3, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=3600"})


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "web", html=True))
