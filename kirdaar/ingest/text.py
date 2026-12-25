"""Chapters, units and quotes. Nothing in this file calls a model."""
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from ..epub import Segment, read_blocks

PART = re.compile(r"(?i)^(part|book|volume)\s+([ivxl]+|\d+|\w+)\b\W*$")
CHAPTER = re.compile(r"(?i)^(chapter|letter|stave|canto)\s+([ivxl]+|\d+)\b[.:]?\s*")
EXTRA = re.compile(r"(?i)^(prologue|epilogue)\b")
NUMERAL = re.compile(r"^[IVXL]+\.?$")
END = re.compile(r"(?i)^(note|the end|the full project|appendix|footnotes)\b")
# A line that introduces a document inside a chapter. Only tried on short
# paragraphs whose style is not that of the running text.
DOCUMENT = re.compile(
    r"(?i)^\W*(letter|telegram(?!, \w+ \d)|memorandum|report from|interview with|log of|pasted in|"
    r"(?:(?:dr|mr|mrs|miss)\. )?[\w.’' ]{2,30}[’']s (?:\w+ )?(?:diary|journal)\b)")
QUOTED = re.compile(r"“[^”]*(?:”|$)")
# Words that mark quoted text as thought rather than spoken.
THOUGHT = re.compile(r"(?i)\b(thought|thinking|to himself|to herself|wondered|flashed|reflected|mused|muttered|"
                     r"crossed (his|her) mind|occurred to)\b")


def read_book(path: Path) -> list[Segment]:
    """One segment per document, or per chapter if it holds no documents.

    Chapters are numbered through the whole book even if each part starts again
    at one. Ids are "<chapter>.<position>", as in kirdaar.epub.
    """
    segments: list[Segment] = []
    number = position = 0
    part = extra = ""
    for b in read_blocks(path):
        if b.tag != "p":
            if number and END.match(b.text):
                break
            if PART.match(b.text):
                part, extra = b.text, ""
                continue
            if EXTRA.match(b.text):
                extra = b.text
                continue
            m = CHAPTER.match(b.text)
            if m or (extra and NUMERAL.match(b.text)):
                number, position = number + 1, 1
                heading = b.text[m.end():].strip() if m else ""
                label = m.group(0).strip() if m else b.text
                title = heading or ", ".join(x.title() if x.isupper() and len(x) > 4 and x == extra else x
                                             for x in (extra or part, label) if x)
                segments.append(Segment(f"{number}.1", number, title))
        elif number:
            if b.cls and len(b.text.split()) <= 40 and DOCUMENT.match(b.text):
                if segments[-1].paragraphs:
                    position += 1
                    segments.append(Segment(f"{number}.{position}", number, b.text))
                else:
                    segments[-1].title = b.text
            else:
                segments[-1].paragraphs.append(b.text)
    return segments


def is_documents(segments: list[Segment]) -> bool:
    """True for a book told in letters and diaries: most chapters are titled as documents."""
    chapters = {s.chapter for s in segments}
    titled = {s.chapter for s in segments if DOCUMENT.match(s.title)}
    return len(titled) > len(chapters) / 2


def plain(text: str) -> str:
    """Letters and digits only, so that quote marks, dashes and spacing don't matter."""
    text = unicodedata.normalize("NFKD", text).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c))).split())


def find_quote(quote: str, paragraphs: list[str], least: int = 2) -> int | None:
    """The 1-based paragraph that holds the quote, or None. An ellipsis may join pieces in order."""
    pieces = [p for p in (plain(x) for x in re.split(r"\.\.\.|…|\[\.*\]", quote)) if p]
    if not pieces or sum(len(p.split()) for p in pieces) < least:
        return None
    for n, paragraph in enumerate(paragraphs, 1):
        text, at = f" {plain(paragraph)} ", 0
        for piece in pieces:
            at = text.find(f" {piece} ", at)
            if at < 0:
                break
            at += len(piece)
        else:
            return n
    return None


def nearest_quote(quote: str, paragraphs: list[str], least: float = 0.9) -> tuple[int, str] | None:
    """The real words behind a slightly miscopied quote, with their paragraph, or None if nothing is that close."""
    if n := find_quote(quote, paragraphs):
        return n, quote
    want = plain(quote).split()
    if len(want) < 4:
        return None
    best = (least, 0, "")
    for n, paragraph in enumerate(paragraphs, 1):
        words = paragraph.split()
        for i in range(max(1, len(words) - len(want) + 1)):
            piece = words[i:i + len(want)]
            if not set(want) & set(plain(" ".join(piece[:3])).split()):
                continue
            score = SequenceMatcher(None, " ".join(want), plain(" ".join(piece)), False).ratio()
            if score > best[0]:
                best = (score, n, " ".join(piece))
    return best[1:] if best[1] else None


def sentences(paragraph: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?…])\s+(?=[“‘(A-Z—])|(?<=[.!?…][”’)])\s+(?=[“‘(A-Z—])", paragraph) if s.strip()]


def clip(sentence: str, names: list[str] = (), most: int = 20) -> str:
    """At most 20 words of a sentence, starting shortly before the first of the names if it is late."""
    words, start = sentence.split(), 0
    for i in range(len(words)):
        if any(f"{plain(' '.join(words[i:i + 4]))} ".startswith(f"{n} ") for n in names):
            start = max(0, i - 6)
            break
    return " ".join(words[start:start + most])


def spoken(paragraph: str) -> str:
    """Only the words said aloud in a paragraph that also holds private thoughts.

    Returns "" when the quoted words may themselves be thoughts.
    """
    outside = QUOTED.sub(" ", paragraph)
    if THOUGHT.search(outside):
        return ""
    return " ".join(QUOTED.findall(paragraph))


def ranges(numbers) -> list[list[int]]:
    """[1, 2, 3, 7] -> [[1, 3], [7, 7]]"""
    out: list[list[int]] = []
    for n in sorted(set(numbers)):
        if out and out[-1][1] == n - 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def numbered(paragraphs: list[str], first: int = 1) -> str:
    return "\n".join(f"[{n}] {p}" for n, p in enumerate(paragraphs, first))
