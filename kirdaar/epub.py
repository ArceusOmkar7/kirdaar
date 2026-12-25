"""Read an EPUB into chapters, and chapters into the documents they contain."""
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

BLOCKS = {"p", "h1", "h2", "h3", "h4", "h5", "h6"}


@dataclass
class Block:
    tag: str
    cls: str
    text: str


@dataclass
class Segment:
    """One diary entry, letter or telegram. `id` is "<chapter>.<position>"."""
    id: str
    chapter: int
    title: str
    paragraphs: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n\n".join(self.paragraphs)


class _Blocks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self._open = [], None

    def _close(self):
        if self._open:
            tag, cls, parts = self._open
            text = " ".join("".join(parts).split())
            if text:
                self.blocks.append(Block(tag, cls, text))
            self._open = None

    def handle_starttag(self, tag, attrs):
        if tag in BLOCKS:
            self._close()
            self._open = (tag, dict(attrs).get("class") or "", [])
        elif tag == "br" and self._open:
            self._open[2].append(" ")

    def handle_endtag(self, tag):
        if tag in BLOCKS:
            self._close()

    def handle_data(self, data):
        if self._open:
            self._open[2].append(data)


def _spine(z: zipfile.ZipFile):
    container = ET.fromstring(z.read("META-INF/container.xml"))
    opf = container.find(".//{*}rootfile").attrib["full-path"]
    root = ET.fromstring(z.read(opf))
    hrefs = {i.attrib["id"]: i.attrib["href"] for i in root.findall(".//{*}manifest/{*}item")}
    for ref in root.findall(".//{*}spine/{*}itemref"):
        yield posixpath.normpath(posixpath.join(posixpath.dirname(opf), unquote(hrefs[ref.attrib["idref"]])))


def read_blocks(path: Path) -> list[Block]:
    blocks = []
    with zipfile.ZipFile(path) as z:
        for name in _spine(z):
            parser = _Blocks()
            parser.feed(z.read(name).decode("utf-8", "replace"))
            parser.close()
            blocks += parser.blocks
    return blocks


def read_segments(path: Path, chapter: str, document: str, end: str, inline: str = "(?!)") -> list[Segment]:
    """Split a book using regexes for chapter headings, document headings and the end.

    `inline` matches document headings set as ordinary text, such as a telegram
    pasted into a diary. The default matches nothing."""
    segments, number, position = [], 0, 0
    for b in read_blocks(path):
        heading = b.tag != "p"
        if heading and number and re.match(end, b.text):
            break
        if heading and (m := re.match(chapter, b.text)):
            number, position = number + 1, 1
            title = b.text[m.end():].strip() or f"Chapter {number}"
            segments.append(Segment(f"{number}.1", number, title))
        elif number and not heading:
            if re.match(inline, b.text) or b.cls in ("letra", "c") and re.match(document, b.text):
                if segments[-1].paragraphs:
                    position += 1
                    segments.append(Segment(f"{number}.{position}", number, b.text))
                else:  # the chapter opens with this document
                    segments[-1].title = b.text
            else:
                segments[-1].paragraphs.append(b.text)
    return segments
