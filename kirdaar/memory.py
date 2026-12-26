"""What a character recalls when asked something: python -m kirdaar.memory [slug]

A Memory is built only from Book.known(), so the two limits are applied before
anything is searched or ranked. Documents are cut into short passages. Each turn,
the passages nearest the question are found by meaning (embeddings, which work
across languages) with a small bonus for matching words and names, then returned
with their neighbours, so the character reads scenes and not fragments.

Vectors are cached on disk by a hash of the exact text embedded, so changed text
is simply embedded again and nothing can go stale. Running this file fills the
cache; otherwise the first question does it.
"""
import hashlib
import math
import re
import sys
import threading
import unicodedata
from array import array
from collections import Counter, OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .book import BOOKS, Book
from .epub import Segment
from .languages import as_devanagari

MODEL = "embeddinggemma-2"
DIMENSIONS = 768
WORDS = 50          # aim for passages of about this many words
RECENT = 450        # words of the latest events that are always in the prompt
RECALLED = 2000     # words brought back for each question
BATCH = 64
WORD_BONUS = 0.06   # what a full match on words and names adds to a cosine
EARLIER = 0.35      # weight of the question read together with the previous turn
AROUND = 2          # passages each side read together as the scene a passage sits in
SCENE = 0.5         # weight of that scene: a question often names the scene, not the detail
NEIGHBOUR = 0.3     # weight of the better neighbour: answers sit near what names them

DATE = re.compile(r"[“\"(]*((?:\d{1,2} [A-Z][a-z]+|[A-Z][a-z]+ \d{1,2})(?=[\s,.—]))")
MONTH = re.compile(r"Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec")
STOP = set("""a about after again all am an and any are as at be became because been before being but by came can
could did do does done down for from get go had has have he her here him his how i if in into is it its just know
like made make me more my no not now of off on once one or our out over own said saw say see she so some such tell
than that the their them then there these they thing think this those to told too up us very was we went were what
when where which who whom why will with would you your mr mrs miss dr happen happened anything something""".split())


@dataclass(frozen=True)
class Passage:
    document: str            # segment id, without any paragraph range
    paragraphs: tuple[int, int]  # first and last paragraph, from 1
    title: str
    date: str
    text: str
    follows: bool            # continues the passage before it, with nothing left out

    @property
    def words(self) -> int:
        return len(self.text.split())


def clean_title(title: str) -> str:
    """Drop editor's notes such as "(Unopened by her.)": the writer could not know that."""
    return " ".join(re.sub(r"\([^)]*\)", " ", title).split()).rstrip(". ")


def written_by(title: str, signs: list[str]) -> bool:
    """Whether the title names this person as the writer, not as the one written to."""
    writer = re.split(r"\bto\b", re.sub(r"[’']", "'", clean_title(title)), maxsplit=1)[0].lower()
    return any(re.sub(r"[’']", "'", s).lower() in writer for s in signs)


def _pieces(text: str) -> list[str]:
    """Cut a long paragraph at sentence ends."""
    pieces, size = [[]], 0
    for sentence in re.split(r"(?<=[.!?][”\"’])\s+|(?<=[.!?])\s+", text):
        n = len(sentence.split())
        if size and size + n > WORDS:
            pieces.append([])
            size = 0
        pieces[-1].append(sentence)
        size += n
    if len(pieces) > 1 and len(" ".join(pieces[-1]).split()) < WORDS // 4:
        pieces[-2:] = [pieces[-2] + pieces[-1]]
    return [" ".join(p) for p in pieces]


def numbered(s: Segment) -> tuple[str, list[int]]:
    """A document's own id, and the number of each paragraph held.

    A partly known document has an id like "21.1:43-54,56-64" and holds only
    those paragraphs."""
    document, _, ranges = s.id.partition(":")
    if not ranges:
        return document, list(range(1, len(s.paragraphs) + 1))
    numbers = [n for r in ranges.split(",") for a, b in [r.lstrip("h").split("-")] for n in range(int(a), int(b) + 1)]
    if len(numbers) != len(s.paragraphs):
        raise ValueError(f"{s.id} holds {len(s.paragraphs)} paragraphs")
    return document, numbers


def split(segments: list[Segment]) -> list[Passage]:
    """Cut documents into passages, never joining text across a missing paragraph."""
    passages: list[Passage] = []
    for s in segments:
        document, numbers = numbered(s)
        title = clean_title(s.title) + (" (the part you know)" if ":" in s.id else "")
        date, opened, held, span, follows = "", "", [], [0, 0], False

        def close():
            nonlocal follows
            if held:
                passages.append(Passage(document, tuple(span), title, opened, "\n".join(held), follows))
                held.clear()
                follows = True

        for number, paragraph in zip(numbers, s.paragraphs):
            if span[1] and number > span[1] + 1:
                close()
                date, follows = "", False
            m = DATE.match(paragraph)
            dated = bool(m and MONTH.search(m[1]))
            for piece in _pieces(paragraph):
                size = sum(len(h.split()) for h in held)
                if size and (size + len(piece.split()) > WORDS * 1.25 or dated and size > WORDS // 3):
                    close()
                if dated:
                    date, dated = m[1], False
                if not held:
                    opened, span = date, [number, number]
                held.append(piece)
                span[1] = number
        close()
    return passages


# --- Names across scripts -------------------------------------------------

_INDIC = dict(zip("कखगघचछजझटठडढणतथदधनपफबभमयरलळवशषसहंङञ"
                  "\u0929\u0931\u0934\u097a\u097b\u097c\u097d\u097e",  # Tamil and Malayalam have a few more, at these places
                  "kkggccjjttddnttddnpfbbmyrllvssshnnn" "nrlnnrll"))
_VOWEL_SIGNS = {chr(c) for c in range(0x0904, 0x0915)}


# Letters and vowel signs of every script from Devanagari to Malayalam; not their digits or full stops.
INDIC_WORD = re.compile("[" + "".join(f"{chr(b)}-{chr(b + 0x63)}{chr(b + 0x70)}-{chr(b + 0x7f)}" for b in range(0x900, 0xd80, 0x80)) + "]+")


def _indic(word: str) -> str:
    """Consonants of a word in any Indian script we use."""
    out = ""
    for i, ch in enumerate(as_devanagari(unicodedata.normalize("NFD", word))):
        if ch in _INDIC:
            out += _INDIC[ch]
        elif not i and ch in _VOWEL_SIGNS:
            out += "a"
    out = re.sub(r"(?<=[vkgtdpb])h", "", out)
    return re.sub(r"(.)\1+", r"\1", out)


def _latin(word: str) -> str:
    """The same rough consonants for an English word."""
    w = re.sub(r"[^a-z]", "", word.lower())
    for a, b in (("sch", "s"), ("tch", "c"), ("ph", "f"), ("ck", "k"), ("sh", "s"), ("th", "t"), ("wh", "v"),
                 ("gh", "g"), ("kh", "k"), ("zh", "j"), ("qu", "kv"), ("x", "ks"), ("ch", "C"), ("w", "v"), ("z", "j")):
        w = w.replace(a, b)
    w = re.sub(r"c(?=[eiy])", "s", w).replace("c", "k").replace("C", "c").replace("q", "k")
    first = "a" if w[:1] in tuple("aeiou") else ""
    w = first + re.sub(r"[aeiou]|(?<!^)y", "", w)
    return re.sub(r"(.)\1+", r"\1", w)


def _stem(word: str) -> str:
    word = word.lower().replace("’", "'").removesuffix("'s").strip("'")
    for end in ("ing", "ed", "es", "s"):
        if len(word) > len(end) + 3 and word.endswith(end):
            return word[:-len(end)]
    return word


def _terms(text: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[A-Za-z][A-Za-z’']*", text) if w.lower() not in STOP]


def names_in(text: str) -> Counter:
    """Capitalised words that are not merely starting a sentence."""
    found = Counter(re.findall(r"(?<=[a-z,;] )((?:(?:Mr|Mrs|Miss|Dr)\.? )?[A-Z][a-z]{2,}(?:[ -](?:[A-Z][a-z]+))*)", text))
    return Counter({n: c for n, c in found.items() if not MONTH.fullmatch(n[:3])})


# --- Vectors ----------------------------------------------------------------

class Vectors:
    """Unit vectors on disk, one byte per dimension, keyed by a hash of the text."""
    SIZE = 16 + DIMENSIONS

    def __init__(self, path: Path, ready: Path | None = None):
        """`ready` holds vectors that come with the book; new ones go to `path`."""
        self.path, self.lock, self.by_key = path, threading.Lock(), {}
        for file in (ready, path):
            if not file or not file.exists():
                continue
            data = file.read_bytes()
            for i in range(0, len(data) - self.SIZE + 1, self.SIZE):
                self.by_key[data[i:i + 16]] = self._unit(array("b", data[i + 16:i + self.SIZE]))

    @staticmethod
    def key(text: str) -> bytes:
        return hashlib.sha256(f"{MODEL}\n{text}".encode()).digest()[:16]

    @staticmethod
    def _unit(v: array) -> tuple[array, float]:
        """The bytes, and what to divide by to give them length 1."""
        return v, math.sqrt(sum(x * x for x in v)) or 1.0

    def get(self, client, texts: list[str]) -> list[tuple[array, float]]:
        with self.lock:
            keys = [self.key(t) for t in texts]
            missing = list({k: t for k, t in zip(keys, texts) if k not in self.by_key}.items())
            for i in range(0, len(missing), BATCH):
                batch = missing[i:i + BATCH]
                rows = b""
                for (key, _), v in zip(batch, client.embed([t for _, t in batch]), strict=True):
                    top = max(map(abs, v))
                    small = array("b", (round(x / top * 127) for x in v))
                    self.by_key[key] = self._unit(small)
                    rows += key + small.tobytes()
                self.path.parent.mkdir(exist_ok=True)
                with open(self.path, "ab") as f:  # one write, as other processes may be adding too
                    if torn := f.tell() % self.SIZE:  # a write was cut short: drop that record
                        f.truncate(f.tell() - torn)
                    f.write(rows)
            return [self.by_key[k] for k in keys]


_caches: dict[Path, Vectors] = {}


class Passing(Vectors):
    """Vectors of readers' own books: in memory only, and forgotten when there are too many."""
    MOST = 25_000

    def __init__(self):
        super().__init__(Path("/nonexistent"))

    def get(self, client, texts: list[str]) -> list[tuple[array, float]]:
        with self.lock:
            if len(self.by_key) > self.MOST:
                self.by_key.clear()
            keys = [self.key(t) for t in texts]
            missing = list({k: t for k, t in zip(keys, texts) if k not in self.by_key}.items())
            batches = [missing[i:i + BATCH] for i in range(0, len(missing), BATCH)]
            with ThreadPoolExecutor(5) as pool:
                for batch, found in zip(batches, pool.map(lambda b: client.embed([t for _, t in b]), batches)):
                    for (key, _), v in zip(batch, found, strict=True):
                        top = max(map(abs, v))
                        self.by_key[key] = self._unit(array("b", (round(x / top * 127) for x in v)))
            return [self.by_key[k] for k in keys]


_passing = Passing()


def vectors(book: Book) -> Vectors:
    if getattr(book, "private", False):
        return _passing
    name = f"{Path(book.config['epub']).stem}.{MODEL}.bin"
    path = BOOKS / ".cache" / name
    if path not in _caches:
        _caches[path] = Vectors(path, BOOKS / name)
    return _caches[path]


def matrix(rows: list[tuple[array, float]]) -> np.ndarray:
    return np.array([np.frombuffer(v, dtype=np.int8) / length for v, length in rows], dtype=np.float32)


# --- Recall -----------------------------------------------------------------

class Memory:
    def __init__(self, book: Book, character: str, chapter: int):
        self.signs = book.characters[character].get("signs", [])
        self.called = book.characters[character].get("called", "")
        self.documents = book.known(character, chapter)
        self.passages = split(self.documents)
        self.store = vectors(book)
        text = "\n".join(p.text for p in self.passages)
        self.names = {local: en for en, spellings in book.config["names"].items() if en in text
                      for local in spellings.values()}
        self.terms = [Counter(_terms(f"{p.title} {p.text}")) for p in self.passages]
        seen = Counter(t for terms in self.terms for t in terms)
        n = len(self.passages)
        self.weight = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in seen.items()}
        self.average = sum(t.total() for t in self.terms) / max(n, 1)
        self.sounds: dict[str, set[str]] = {}
        for word in {w for name in names_in(text) for w in re.findall(r"[A-Z][a-z]{2,}", name)}:
            if len(_latin(word)) >= 3 and _stem(word) in self.weight:
                self.sounds.setdefault(_latin(word), set()).add(_stem(word))

        self.latest = self._recent()
        self.lock, self.read = threading.Lock(), None
        # One stretch in three is enough where every vector is made while the reader waits.
        self.stride = 3 if getattr(book, "private", False) else 1

    def _recent(self) -> set[int]:
        """The latest events, always in mind."""
        chosen, size = set(), 0
        for i in range(len(self.passages) - 1, -1, -1):
            size += self.passages[i].words
            if chosen and size > RECENT:
                break
            chosen.add(i)
        return chosen

    def _together(self, i: int, j: int) -> bool:
        """Whether two passages next to each other in the list are one run of text."""
        return 0 <= i < j < len(self.passages) and self.passages[j].follows

    def excerpts(self, chosen: set[int]) -> str:
        """Passages in story order, under the title and date of their document."""
        out, last = [], None
        for i in sorted(chosen):
            p = self.passages[i]
            # Without this, a character who has read a diary takes its "I" for themselves.
            if self.called and not p.title.startswith("Told by "):  # a narrated book: they are "he" or "she" in it
                heading = f"[YOU LIVED THROUGH THIS. {self.called} is you.]"
            else:
                whose = "YOUR OWN WORDS" if written_by(p.title, self.signs) else "SOMEONE ELSE'S WORDS, \"I\" is not you"
                heading = f"[{whose}: {p.title}{', ' + p.date if p.date else ''}]"
            if last is not None and last == i - 1 and self._together(last, i) and (
                    not p.date or p.date == self.passages[last].date):
                out.append(p.text)
            else:
                out.append(f"\n{heading}\n{p.text}")
            last = i
        return "\n".join(out).strip()

    def recall(self, client, question: str, before: str = "", words: int = RECALLED) -> str:
        """What comes to mind on hearing this, apart from the latest events."""
        try:
            scores = self.scores(client, question, before)
        except Exception as e:  # better to search by words alone than not to answer
            print(f"Embedding failed, searching by words only: {e}", flush=True)
            scores = self.word_scores(question, before)
        return self.excerpts(self.choose(scores, words))

    def choose(self, scores: list[float], words: int) -> set[int]:
        chosen, size = set(), 0
        for i in sorted(range(len(scores)), key=scores.__getitem__, reverse=True):
            if size >= words or scores[i] <= 0:
                break
            for j in (i - 1, i, i + 1):
                near = j == i or (self._together(j, i) if j < i else self._together(i, j))
                if near and j not in chosen and j not in self.latest:
                    chosen.add(j)
                    size += self.passages[j].words
        return chosen

    def people(self, most: int = 50) -> list[str]:
        """Names of people and places in these documents, commonest first."""
        found = names_in("\n".join(p.text for p in self.passages))
        names = [n for n, c in found.most_common(most) if c > 1]
        return names + [n for n in dict.fromkeys(self.names.values()) if n not in names]

    def query_terms(self, question: str) -> set[str]:
        """Words to look for: English words, and names written in an Indian script."""
        terms = set(_terms(question))
        for local, en in self.names.items():
            if local in question:
                terms |= set(_terms(en))
        for word in INDIC_WORD.findall(question):
            sound = _indic(word)
            for i in range(len(sound), 2, -1):  # endings are joined on: मॉरिसबद्दल
                if sound[:i] in self.sounds:
                    if i == len(sound) or i >= 3 and len(sound) - i <= 5:
                        terms |= self.sounds[sound[:i]]
                    break
        return {t for t in terms if t in self.weight}

    def _words(self, question: str) -> list[float]:
        """BM25 as a share of the best possible, 0 to 1."""
        terms = self.query_terms(question)
        best = sum(self.weight[t] for t in terms) * 2.2
        if not best:
            return [0.0] * len(self.passages)
        out = []
        for counts in self.terms:
            norm = 1.2 * (0.25 + 0.75 * counts.total() / self.average)
            out.append(sum(self.weight[t] * counts[t] * 2.2 / (counts[t] + norm) for t in terms if t in counts) / best)
        return out

    def prepare(self, client) -> list[tuple[array, float]]:
        """Vectors for every passage, each read with the end of the one before it."""
        texts = []
        for i, p in enumerate(self.passages):
            lead = self.passages[i - 1].text[-200:] + " " if self._together(i - 1, i) else ""
            texts.append(f"title: none | text: {lead}{p.text}")
        return self.store.get(client, texts)

    def scenes(self, client) -> list[tuple[array, float]]:
        """Vectors for the stretch of text around every passage, with its title and date."""
        texts = []
        for i, p in enumerate(self.passages):
            i = min(i // self.stride * self.stride + self.stride // 2, len(self.passages) - 1)
            p, first, last = self.passages[i], i, i
            while first > i - AROUND and self._together(first - 1, first):
                first -= 1
            while last < i + AROUND and self._together(last, last + 1):
                last += 1
            texts.append(f"title: none | text: {p.title}{', ' + p.date if p.date else ''}. "
                         + " ".join(q.text for q in self.passages[first:last + 1]))
        return self.store.get(client, texts)

    def _blend(self, alone: list[float], together: list[float]) -> list[float]:
        """Mix the question alone with the question in context, then let neighbours help."""
        s = [(1 - EARLIER) * a + EARLIER * b for a, b in zip(alone, together)]
        out = []
        for i, x in enumerate(s):
            near = [s[j] for j, joined in ((i - 1, self._together(i - 1, i)), (i + 1, self._together(i, i + 1))) if joined]
            out.append((1 - NEIGHBOUR) * x + NEIGHBOUR * max(near) if near else x)
        return out

    def word_scores(self, question: str, before: str = "") -> list[float]:
        return self._blend(self._words(question), self._words(f"{before} {question}"))

    def warm(self, client) -> None:
        """Get the vectors ready: once for each character and chapter, whoever is talking."""
        with self.lock:
            if self.read is None:
                self.read = matrix(self.prepare(client)), matrix(self.scenes(client))

    def scores(self, client, question: str, before: str = "") -> list[float]:
        """How closely each passage bears on the question. `before` is the previous turn."""
        asked = [question, f"{before}\n{question}"] if before else [question]
        self.warm(client)
        queries = np.array(client.embed([f"task: search result | query: {q}" for q in asked]), dtype=np.float32).T
        near, wide = self.read[0] @ queries, self.read[1] @ queries
        for column, text in enumerate(asked):
            near[:, column] += WORD_BONUS * np.array(self._words(text), dtype=np.float32)
        scene = (1 - EARLIER) * wide[:, 0] + EARLIER * wide[:, -1]
        blended = np.array(self._blend(near[:, 0].tolist(), near[:, -1].tolist()))
        return ((1 - SCENE) * blended + SCENE * scene).tolist()


MOST = 8  # memories kept ready; each takes up to about 25 MB late in a book
_ready: OrderedDict[tuple, Memory] = OrderedDict()
_ready_lock = threading.Lock()


def memory_of(book: Book, character: str, chapter: int) -> Memory:
    """A character's memory at a chapter, shared by everyone talking to them there."""
    if getattr(book, "private", False):
        return Memory(book, character, chapter)  # belongs to one conversation, and goes with it
    key = (id(book), character, chapter)
    with _ready_lock:
        if key not in _ready:
            _ready[key] = Memory(book, character, chapter)
            while len(_ready) > MOST:
                _ready.popitem(last=False)
        _ready.move_to_end(key)
        return _ready[key]


def main(slug: str) -> None:
    """Embed everything a book can need, and write just that beside the book's config."""
    from .meter import Metered
    from .shelf import open_book
    book, client = open_book(slug), Metered()
    store, used = vectors(book), {}
    for character, person in book.characters.items():
        for chapter in range(person["from_chapter"], person.get("to_chapter", book.config["last_supported_chapter"]) + 1):
            m = Memory(book, character, chapter)
            m.store = type("Noting", (), {"get": lambda _, c, texts: (used.update(dict.fromkeys(texts)), store.get(c, texts))[1]})()
            m.prepare(client)
            m.scenes(client)
        print(f"{character}: {len(m.passages)} passages at the end")
    out = BOOKS / f"{Path(book.config['epub']).stem}.{MODEL}.bin"
    out.write_bytes(b"".join(store.key(t) + store.by_key[store.key(t)][0].tobytes() for t in used))
    print(f"{len(used)} vectors, {out.stat().st_size / 1e6:.1f} MB in {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "dracula")
