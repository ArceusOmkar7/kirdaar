import json

import pytest

from kirdaar import memory
from kirdaar.book import BOOKS, Book
from kirdaar.epub import Segment
from kirdaar.memory import Memory, Vectors, clean_title, split
from kirdaar.talk import Conversation

pytestmark = pytest.mark.skipif(not (BOOKS / "dracula.epub").exists(),
                                reason="run: python -m kirdaar.fetch dracula")


@pytest.fixture(scope="module")
def book():
    return Book("dracula")


@pytest.fixture(autouse=True)
def own_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "vectors", lambda book: Vectors(tmp_path / "v.bin"))


class Client:
    """Every text gets a vector made from its letters: enough to test the plumbing."""
    def __init__(self):
        self.embedded, self.sent = [], []

    def embed(self, texts):
        self.embedded += texts
        return [[1.0 + t.count(chr(97 + i % 26)) for i in range(memory.DIMENSIONS)] for t in texts]

    def chat(self, messages):
        self.sent.append([dict(m) for m in messages])
        return "Yes."

    def yes_no(self, state, questions, choose=None):
        return dict.fromkeys(questions, 0.0)


def test_passages_hold_all_the_known_text_in_order(book):
    known = book.known("mina", 14)
    passages = split(known)
    for s in known:
        joined = " ".join(p.text for p in passages if p.document == s.id)
        assert " ".join(joined.split()) == " ".join(s.text.split())
    assert max(p.words for p in passages) < 200


def test_only_known_text_is_ever_embedded_or_sent(book):
    client = Client()
    talk = Conversation(book, client, "jonathan", 4)
    talk.say("Tell me about the Count.")
    talk.say("And the wolves?")
    known = "\n".join(s.text for s in book.known("jonathan", 4))
    assert all(line in known for p in talk.memory.passages for line in p.text.split("\n"))
    documents = [t for t in client.embedded if t.startswith("title:")]
    assert len(documents) == 2 * len(talk.memory.passages)  # each passage, and the scene around it
    sent = json.dumps([documents, client.sent], ensure_ascii=False)
    for later in ("Van Helsing", "Renfield", "Agatha", "Lucy", "Whitby Abbey"):
        assert later not in sent


def test_a_partly_known_document_never_joins_across_a_gap():
    text = [f"Paragraph {n} is about the thing numbered {n}." for n in (2, 3, 7, 8)]
    passages = split([Segment("21.1:2-3,7-8", 21, "DR. SEWARD’S DIARY (only part)", text)])
    assert [(p.document, p.paragraphs, p.follows) for p in passages] == [
        ("21.1", (2, 3), False), ("21.1", (7, 8), False)]
    assert passages[0].title == "DR. SEWARD’S DIARY (the part you know)"
    with pytest.raises(ValueError):
        split([Segment("21.1:2-9", 21, "x", text)])


def test_a_gap_is_kept_from_the_embedding_the_scoring_and_the_excerpt(book, monkeypatch):
    whole = next(s for s in book.segments if s.id == "3.1")
    part = Segment("3.1:2-4,9-12", 3, whole.title, whole.paragraphs[1:4] + whole.paragraphs[8:12])
    monkeypatch.setattr(book, "known", lambda *a: [part])
    m, client = Memory(book, "jonathan", 4), Client()
    m.latest = set()
    m.prepare(client)
    first = next(i for i, p in enumerate(m.passages) if p.paragraphs[0] == 9)
    assert not m.passages[first].follows
    assert client.embedded[first] == f"title: none | text: {m.passages[first].text}"
    for hidden in whole.paragraphs[4:8]:
        assert not any(hidden[:60] in t for t in client.embedded)
    scores = [0.0] * len(m.passages)
    scores[first] = 1.0
    assert first - 1 not in m.choose(scores, 10)
    assert m._blend(scores, scores)[first - 1] == 0
    assert m.excerpts({first - 1, first}).count(f": {whole.title}") == 2


def test_editors_notes_in_titles_are_dropped():
    # Mina wrote this letter; that Lucy never opened it is not hers to know.
    assert clean_title("Letter, Mina Harker to Lucy Westenra. (Unopened by her.)") == "Letter, Mina Harker to Lucy Westenra"


@pytest.mark.parametrize("question", [
    "What became of Mr. Swales?", "मिस्टर स्वेल्स का क्या हुआ?", "मिस्टर स्वेल्सचं काय झालं?", "મિસ્ટર સ્વેલ્સનું શું થયું?"])
def test_names_match_in_every_script_without_embeddings(book, question):
    m = Memory(book, "mina", 8)
    assert "swal" in m.query_terms(question)
    assert "found dead" in m.recall(None, question)  # no client: falls back to words


def test_unknown_names_find_nothing(book):
    m = Memory(book, "jonathan", 4)
    assert not m.query_terms("रेनफील्ड")
    assert m.recall(None, "रेनफील्ड") == ""


def test_the_stable_part_comes_first_and_history_stays_clean(book):
    client = Client()
    talk = Conversation(book, client, "mina", 8)
    talk.say("Who was Mr. Swales?")
    talk.say("What happened to him then?")
    one, two = client.sent
    assert one[0] == two[0] and "What comes back to you" in two[-1]["content"]
    assert [m["content"] for m in two[1:-1]] == ["…", talk.opening, "Who was Mr. Swales?", "Yes."]
    assert any("Who was Mr. Swales?\nYes.\nWhat happened to him then?" in t for t in client.embedded)
    assert len(json.dumps(two)) < 40_000


def test_vectors_are_kept_on_disk_and_embedded_once(tmp_path):
    client = Client()
    first = Vectors(tmp_path / "x.bin").get(client, ["one", "two", "one"])
    again = Vectors(tmp_path / "x.bin").get(client, ["two", "one"])
    assert client.embedded == ["one", "two"]
    assert again == [first[1], first[0]]


def test_a_torn_cache_file_is_repaired(tmp_path):
    path, client = tmp_path / "x.bin", Client()
    Vectors(path).get(client, ["one", "two"])
    path.write_bytes(path.read_bytes()[:-5])
    Vectors(path).get(client, ["two", "three"])
    Vectors(path).get(client, ["one", "two", "three"])
    assert client.embedded == ["one", "two", "two", "three"]


def test_each_memory_says_whose_words_it_is(book):
    from kirdaar.memory import written_by
    mina = book.characters["mina"]["signs"]
    for title, own in [("MINA MURRAY’S JOURNAL", True), ("Letter, Mina Harker to Lucy Westenra.", True),
                       ("Letter, Lucy Westenra to Mina Harker.", False), ("Letter, Mrs. Harker to Van Helsing.", True),
                       ("Letter, Van Helsing to Mrs. Harker.", False), ("JONATHAN HARKER’S JOURNAL—continued", False),
                       ("(Pasted in Mina Murray’s Journal.) From a Correspondent.", False)]:
        assert written_by(title, mina) is own, title
    m = Memory(book, "mina", 14)
    castle = next(i for i, p in enumerate(m.passages) if p.document == "3.1")
    assert "SOMEONE ELSE'S WORDS" in m.excerpts({castle})
