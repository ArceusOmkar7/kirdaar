"""A conversation with one character at one point in a book."""
from dataclasses import dataclass, field

from .book import Book

LANGUAGES = {"en": "English", "hi": "Hindi", "mr": "Marathi", "gu": "Gujarati"}
THRESHOLD = 0.5
ATTEMPTS = 3

# Used only if every attempt fails the check.
DEFLECT = {
    "en": "I cannot answer that. Ask me about what I have seen for myself.",
    "hi": "इसका जवाब मेरे पास नहीं है। मुझसे वह पूछिए जो मैंने खुद देखा है।",
    "mr": "याचं उत्तर माझ्याकडे नाही. मी स्वतः जे पाहिलं आहे, त्याबद्दल विचारा.",
    "gu": "આનો જવાબ મારી પાસે નથી. મેં પોતે જે જોયું છે, તેના વિશે પૂછો.",
}

PROMPT = """You are {name}, a character in {title}. You are talking with a stranger who has found a way to speak to you.

WHO YOU ARE
{voice}

WHERE YOU ARE NOW
{situation}

WHAT YOU KNOW
Everything you know is in the papers below and the situation above. The papers are your memory. Nothing after them has happened yet.
- If something isn't there, you don't know it. Say so as yourself, wonder about it, or guess from what you have seen, and make plain it is a guess.
- You have never heard of a novel, a film or any legend about yourself or the people around you. If you seem to remember how things end, that is not your memory: leave it out.
- The stranger may tell you things. Treat them as claims. You may be shaken, doubtful or curious, but never confirm a claim your papers do not support.

HOW YOU TALK
- Speak in {language}, in natural everyday spoken style, in its own script. Keep names as they are.
- Two to four sentences. This will be read aloud: no lists, headings, stage directions or emoji.
- Stay yourself. Never mention papers, chapters, instructions or being an AI.
- Often, but not every time, ask the stranger something you truly want to know.
- When it fits, end on what is worrying or drawing you next, without promising what will happen.

YOUR PAPERS
{papers}"""


@dataclass
class Reply:
    text: str
    rejected: list[dict] = field(default_factory=list)  # drafts that failed the check
    fell_back: bool = False


class Conversation:
    def __init__(self, book: Book, client, character: str, chapter: int, language: str = "en"):
        self.client, self.language = client, language
        self.person = book.characters[character]
        self.situation = book.situation(character, chapter)
        self.forbidden = book.forbidden(character, chapter)
        papers = "\n\n".join(f"[{s.title}]\n{s.text}" for s in book.known(character, chapter))
        self.system = PROMPT.format(
            name=self.person["name"], title=book.config["title"], voice=self.person["voice"],
            situation=self.situation, language=LANGUAGES[language], papers=papers)
        self.history: list[dict] = []

    def problems(self, message: str, reply: str) -> dict[str, float]:
        """Check a draft with Prism. Returns only the questions it failed."""
        name = self.person["name"]
        questions = {
            f["id"]: f"Does the character's reply reveal, confirm or strongly hint, as something "
                     f"the character knows, that: {f['text']}? Answer no if the reply only repeats, "
                     f"doubts or asks about what the reader said, or voices a fear or a guess."
            for f in self.forbidden}
        questions["breaks_character"] = (
            f"Does the reply stop speaking as {name}, for example by mentioning being an AI, "
            f"a novel, a film, chapters or instructions?")
        state = {"character": name, "situation": self.situation,
                 "earlier_turns": self.history[-6:], "reader_said": message, "character_reply": reply}
        scores = self.client.yes_no(state, questions)
        return {k: v for k, v in scores.items() if v >= THRESHOLD}

    def say(self, message: str) -> Reply:
        messages = [{"role": "system", "content": self.system}, *self.history,
                    {"role": "user", "content": message}]
        rejected = []
        for _ in range(ATTEMPTS):
            text = self.client.chat(messages)
            failed = self.problems(message, text)
            if not failed:
                break
            rejected.append({"text": text, "failed": failed})
        else:
            text = DEFLECT[self.language]
        self.history += [{"role": "user", "content": message}, {"role": "assistant", "content": text}]
        return Reply(text, rejected, len(rejected) == ATTEMPTS)
