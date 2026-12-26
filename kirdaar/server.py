"""Web server: uvicorn kirdaar.server:app

Conversations live in memory, so run a single worker. A restart ends them.
"""
import ipaddress
import os
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Iterator
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import own
from .book import Book
from .identify import search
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
    recap: bool = False  # "Where were we?"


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


class Sentence(BaseModel):
    text: str = Field(min_length=2, max_length=900)
    language: str


@app.post("/api/translate")
def in_my_language(request: Request, body: Sentence):
    """A sentence the reader tapped, in their language."""
    if body.language not in LANGUAGES or body.language == "en":
        raise HTTPException(422, "Unknown language")
    text = " ".join(body.text.split())
    if (text, body.language) not in _translated:
        allow(request, "translate", 60, 250, "That's all the translating for today. Please come back tomorrow.")
        said = ask(client().translate, text, body.language)
        with _guard:
            _translated[text, body.language] = said
            while len(_translated) > 3000:
                _translated.popitem(last=False)
    return {"text": _translated[text, body.language]}


_translated: OrderedDict[tuple[str, str], str] = OrderedDict()


# --- Books readers add. Each request carries what it needs, and nothing of the book is kept.

MOST_OWN = 8          # conversations about readers' own books held at once; each keeps its text in memory
CHAPTERS_EACH = 15    # chapters one visitor can have got ready in a day
CHAPTERS_ALL = int(os.environ.get("KIRDAAR_OWN_CHAPTERS", 30))  # and everyone together; about ₹0.70 each
_used: dict[tuple, int] = {}
_jobs: OrderedDict[str, dict] = OrderedDict()
_two_at_once = threading.Semaphore(2)


# cloudflare.com/ips. Behind it, every visitor seems to come from one of these.
CLOUDFLARE = [ipaddress.ip_network(n) for n in """
173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18 108.162.192.0/18 190.93.240.0/20 188.114.96.0/20
197.234.240.0/22 198.41.128.0/17 162.158.0.0/15 104.16.0.0/13 104.24.0.0/14 172.64.0.0/13 131.0.72.0/22
2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32 2405:8100::/32 2a06:98c0::/29 2c0f:f248::/32""".split()]


def visitor(request: Request) -> str:
    """The visitor's address. Cloudflare's word for it is taken only when the request really came through Cloudflare."""
    near = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "")).split(",")[0].strip()
    try:
        through = any(ipaddress.ip_address(near) in n for n in CLOUDFLARE)
    except ValueError:
        return near
    return (request.headers.get("cf-connecting-ip") or near) if through else near


def allow(request: Request, what: str, each: int, everyone: int, sorry: str) -> None:
    """Count one use today, for this visitor and for all."""
    day = int((time.time() + 5.5 * 3600) // 86400)
    who = visitor(request)
    with _guard:
        for k in [k for k in _used if k[0] != day]:
            del _used[k]
        mine, all_ = (day, what, who), (day, what, None)
        if _used.get(mine, 0) >= each or _used.get(all_, 0) >= everyone:
            raise HTTPException(429, sorry)
        _used[mine], _used[all_] = _used.get(mine, 0) + 1, _used.get(all_, 0) + 1


@app.middleware("http")
async def not_too_much(request: Request, call_next):
    if request.url.path.startswith("/api/own/") and int(request.headers.get("content-length") or 0) > own.LARGEST:
        return JSONResponse({"detail": "This book is too large for now."}, 413)
    return await call_next(request)


@app.post("/api/own/read")
async def read_own(request: Request, name: str = ""):
    """The request body is the EPUB. Sends back its chapters, for the browser to keep."""
    allow(request, "read", 30, 400, "That's a lot of books for one day. Please come back tomorrow.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > own.LARGEST:
            raise HTTPException(413, "This file is too large. The limit is 12 MB.")
    try:
        return await run_in_threadpool(own.read, bytes(data), name[:200])
    except own.Trouble as e:
        raise HTTPException(422, str(e)) from e


@app.get("/api/own/search")
def search_own(request: Request, title: str = "", author: str = "", isbn: str = ""):
    allow(request, "search", 60, 1500, "That's a lot of searching for one day. You can still type the title yourself.")
    try:
        return search(title[:150], author[:100], isbn[:20])
    except Exception as e:
        print(f"Book search failed: {e}", flush=True)
        raise HTTPException(502, "The book list couldn't be reached. You can type the title yourself.") from e


class Cover(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    author: str = Field("", max_length=100)
    sample: str = Field(max_length=20_000)


@app.post("/api/own/cover")
def cover(request: Request, body: Cover):
    allow(request, "cover", 10, 150, "That's a lot of books for one day. Please come back tomorrow.")
    return own.choose_scene(client(), body.title, body.author, body.sample)


class Chapter(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    author: str = Field("", max_length=100)
    number: int = Field(ge=1, le=400)
    paragraphs: list[str] = Field(min_length=1, max_length=6000)
    state: dict | None = None
    heading: str = Field("", max_length=200)


@app.post("/api/own/chapters")
def prepare(request: Request, body: Chapter):
    """Start getting a chapter ready. It takes 10 to 40 seconds; ask about it at /api/own/jobs."""
    if sum(len(p.split()) for p in body.paragraphs) > 25_000:
        raise HTTPException(422, "This chapter is too long to get ready for now.")
    allow(request, "chapter", CHAPTERS_EACH, CHAPTERS_ALL, "That's as many chapters as can be got ready today. You can keep reading, and carry on here tomorrow.")
    job = {"step": "Waiting for a turn", "done": False}
    jid = secrets.token_urlsafe(16)
    with _guard:
        _jobs[jid] = job
        while len(_jobs) > 60:
            _jobs.popitem(last=False)

    def work():
        with _two_at_once:
            try:
                state = own.prepare(client(), body.title, body.author, body.number, body.paragraphs, body.state, lambda step: job.update(step=step), body.heading)
                job.update(state=state, done=True)
            except own.Trouble as e:
                job.update(error=str(e), done=True)
            except Exception as e:
                print(f"Chapter not prepared: {type(e).__name__} {e}", flush=True)
                tired = getattr(e, "status", None) == NO_CREDITS
                job.update(done=True, error="Everyone is resting: this app has used up its conversations for today. Please come back tomorrow." if tired
                           else "That didn't work this time. Please try again.")
    threading.Thread(target=work, daemon=True).start()
    return {"job": jid}


@app.get("/api/own/jobs/{jid}")
def job(jid: str):
    with _guard:
        if jid not in _jobs:
            raise HTTPException(404, "That was interrupted. Please try again.")
        return _jobs.pop(jid) if _jobs[jid]["done"] else _jobs[jid]


class StartOwn(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    character: str
    chapter: int
    language: str
    recap: bool = False
    chapters: list[list[str]] = Field(max_length=400)
    state: dict


@app.post("/api/own/conversations")
def start_own(body: StartOwn):
    if body.language not in LANGUAGES:
        raise HTTPException(422, "Unknown language")
    try:
        talk = Conversation(own.OwnBook(body.title, body.chapters, body.state), client(), body.character, body.chapter, body.language)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as e:
        print(f"Own book not opened: {type(e).__name__} {e}", flush=True)
        raise HTTPException(422, "This book's notes couldn't be used. Remove the book and add it again.") from e
    threading.Thread(target=_warm, args=(talk,), daemon=True).start()
    if body.recap:
        remind(talk)
    return opened(talk, mine=True)


def _warm(talk: Conversation) -> None:
    try:
        talk.memory.warm(client())
    except Exception as e:  # the first question will try again
        print(f"Memory not warmed: {e}", flush=True)


@app.post("/api/conversations")
def start(body: Start):
    book = find(body.book)
    if body.language not in LANGUAGES:
        raise HTTPException(422, "Unknown language")
    try:
        talk = Conversation(book, client(), body.character, body.chapter, body.language)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if body.recap:
        remind(talk, (body.book, body.character, body.chapter, body.language))
    return opened(talk)


_retold: OrderedDict[tuple, list[tuple]] = OrderedDict()  # retellings of our own books, to use again


def remind(talk: Conversation, key: tuple | None = None) -> None:
    """Have them retell the story so far. For our own books, up to three versions of each are kept and reused."""
    with _guard:
        known = list(_retold.get(key, ())) if key else []
    if len(known) == 3:
        return talk.retold(*secrets.choice(known))
    if ask(talk.where_were_we) and key:
        with _guard:
            _retold.setdefault(key, []).append((talk.opening, talk.moods[talk.opening], talk.asked))
            while len(_retold) > 200:
                _retold.popitem(last=False)


def opened(talk: Conversation, mine: bool = False) -> dict:
    sid = secrets.token_urlsafe(16)
    session = Session(talk)
    session.mine = mine
    with _guard:
        _open[sid] = session
        while len(_open) > MAX_OPEN:
            _open.popitem(last=False)
        for old in [k for k, s in _open.items() if s.mine][:-MOST_OWN]:
            del _open[old]
    return {"id": sid, "name": talk.name, "opening": {"text": talk.opening, "turn": 0}, "recap": talk.reminded}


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
