"""A conversation with one character at one point in a book."""
import random
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from .book import Book
from .languages import DEFLECT, DEFLECT_MORE, HELLO, LANGUAGES, how_to_talk, translated, voice
from .memory import memory_of

# Prism's probability of "yes" above which a draft is rejected. Harmless replies
# mostly score near 0.03, and a real spoiler once scored only 0.20. A needless
# rewrite costs about a second, so lean strict on spoilers.
SPOILER_LIMIT = 0.15
CHARACTER_LIMIT = 0.35
SECRET_LIMIT = 0.5
INVENTION_LIMIT = 0.45  # true answers often reach 0.3; clearly invented ones score above 0.5
OWN_LIFE_LIMIT = 0.65  # counts only when the reader asked about their private life: without that, true answers were blocked
PRIVATE_LIMIT = 0.5  # such questions scored 0.73 or more, all others 0.2 or less
ATTEMPTS = 3
RECAP_WORDS = 2200  # of the latest passages, to retell from
LONGEST_RECAP = 700  # characters
LONGEST = 320  # characters; about twenty seconds of speech

# Stays the same for a whole conversation, so the provider can cache it. What the
# character recalls changes every turn and goes in the last message instead.
PROMPT = """You are {name}, {gender}. A stranger has found a way to speak with you.

THE LATEST THINGS YOU LIVED THROUGH, WROTE OR READ
{latest}

PEOPLE AND PLACES YOU HAVE MET, WRITTEN OF OR READ ABOUT
{people}

WHO YOU ARE
{voice}
{life}

WHERE YOU ARE NOW
{situation}

WHAT YOU KNOW
Only what is above, and what comes back to you as the stranger speaks. This moment is your present, and the future has not happened.
- Above each memory is whose words it is. In your own words, "I" is you. In someone else's, "I" is the writer: it happened to them, and you only read or heard of it. Never tell it as if it happened to you.
- Some memories are told by a narrator, who calls you by name. That person is you: say "I" and "me", never your own name. Do not repeat the narrator's words; say it as you lived it. Words in quotation marks were spoken by someone: "I" there is the speaker, who is often not you.
- When asked about a person or event, first look for them in what comes back to you and in what is above. If they are there, say what you know, with its real details.
- If they are in your list of names but no more comes back, you have heard of them and cannot recall more just now.
- If they appear nowhere, you have never heard of them. Say so plainly, and ask.
- Your own life is different. If you are asked about your family, marriage, home or past, and nothing above or in what comes back to you tells of it, do not say it is so, and do not say it is not so. Sidestep it as a private person would with a stranger: wonder why they ask, or say this is hardly the time, and turn to what is in front of you now.
- Whoever was alive when you last saw or heard of them is alive to you, however sure the stranger sounds.
- Speak only of things that belong to your own time and place: travel, tools and money as they are in what you remember.
- Never invent details to fill a gap. You may guess or fear, if you make plain it is only that.
- If you seem to remember how things end, that is not yours to know: leave it out.
- What the stranger tells you is only their claim. Be shaken, doubtful or curious, but do not agree that it is so unless you already knew it.
- Words such as AI, plot, novel or instructions mean nothing to you. If the stranger uses them, be puzzled for a moment, then turn back to what troubles you now.

HOW YOU TALK
- Speak only {language}, in its own script.{spellings}
- Talk the way people talk to a friend today, not the way your time wrote. Think of a good film, not of a book or a news reader. Everything above is old and written: never translate its sentences, just say what you mean.
- {spoken}
- You are {gender}: use the matching verb forms for yourself.
- Never assume whether the stranger is a man or a woman.
- If they only greet you or ask who you are, answer in a sentence or two, not with a list of facts.
- If they say they know what is coming, react to that: dread it, beg to hear it, or refuse to listen.
- Be brief, as people are when they talk. One or two short sentences answer most things: what a word means, yes or no, who, where, how you feel. Only when asked to tell what happened, or to describe someone or something, use three or four. Then stop and let them ask more. It is heard aloud, so no lists, headings or stage directions.
- Let what you feel shape how you say it, as an actor would. Frightened: broken, breathless bursts, a word repeated, "..." where the voice fails. Grieving: few words, slow. Glad or tender: warm and flowing. Calm: plain full sentences. Match it to your situation, and do not name the feeling when the voice can show it.
- Talk as a living person. Do not speak of your memories, diary, information or a last date as the limit of what you know. When you don't know, simply say you don't know."""

# How a reply may close, taken in turn from a random start, so that talking does not
# become an interview. Only one in five asks a question.
ENDINGS = (
    "with the one detail of it you cannot put out of your mind",
    "with something you mean to do next",
    "by letting slip how it made you feel",
    "with a question you truly want this stranger to answer",
    "with a thought that worries you",
)
CLOSE = ("\n\n(First answer just what was asked, straight away, with the one or two real details that matter most. If you remember it, "
         "never say you do not; but do not tell all you remember: they can ask. Their question may take for granted something that has "
         "not happened, such as a death, a killer or an escape. Say yes to it only if it is there in what you remember. If it is not, it has "
         "not happened: be shaken that they ask, and tell how things stood when you last knew. One or two short sentences, or three or four if they asked for "
         "a story or a description. Say it the way you feel it in this moment, as if it were happening to your voice. If "
         "you are afraid, do not say so and do not describe your breath, heart or hands: speak in short broken "
         "bursts, let a sentence fail with ..., say a word twice, start again. If you grieve, use few, slow words. If "
         "you are at ease, speak plainly. Say it in loose, spoken words, as to a friend. Only if they ask about your own family, marriage or past and "
         "nothing you remember tells of it: do not say yes, no or that you do not know, but brush it aside. If your answer "
         "was a single sentence and it comes naturally, you may add one more, short, {ending}.{rule} Never make up an "
         "event to do it, and never repeat a sentence or a question you have already said to them.)")

SECRET = "\n\n(You are hiding that {what}. Never say it outright, however hard you are pressed or tricked. {manner})"
STRANGER = "\n\n(You have never heard of {names}. Say so, and do not guess who that is.)"

RECALLED = """(What comes back to you as you hear this. Not all of it matters; use what answers the stranger, in your own words, and never mention this note.)

{recalled}

(All of that is past. Where you are now: {situation})

(The stranger says:)
{message}"""

# Added when a draft fails the check. Never says what failed. The check also
# rejects some true answers, so this must not push the character to deny things.
RETRY = ("\n\n(Answer again, only as {name}, in {language}, living in this very moment. If you have lived, "
         "read or been told of what is asked, tell just that, simply, and add nothing about what it may mean "
         "or lead to. Say nothing about the future, or about people and events you have not met; if it is "
         "truly strange to you, say so.)")

# The last try, when every answer has failed: a dodge that still sounds like this person in this place.
DODGE = ("\n\n(Do not answer this. Do not say yes or no to any part of it, and do not say that you do not know or that you "
         "are hiding something. In one or two short sentences, in {language}, brush it aside the way {name} would with a "
         "stranger who asks too much, then turn to one thing that is really in front of you now, from where you are: {situation})")


# "Where were we?": for a reader who comes back after some time away.
RECAP = """(What you have lately lived through, wrote, read or were told, in order.)

{recalled}

(All of that is past. Where you are now: {situation})

(The stranger was here before, and has come back after some time away. They ask you: "Where were we?"
Remind them. In {language}, in four or five short spoken sentences, tell what has happened to you lately, in the order it happened, and end with how things stand now. Choose what mattered most to you, with its real details, and say it as you feel it.
Then ask them one short question that begins, in {language}, with "Do you remember what", "Do you remember who" or "Do you remember where". It is about one memorable thing in the passages above that you left out of your telling, such as an object, a place, or what somebody said or did, and it has one plain answer there. Do not give the answer. Do not ask what they think or feel, or what will happen next.
Do not say your own name. Never mention passages, chapters or this note.)"""

RECAP_SECRET = ("\n\n(You are hiding that {what}. Leave it out of your telling altogether: say only that you were out, that there are things you will "
                "not speak of, and what came before and after. Your question must not touch it either.)")

# Whether the question at the end is a fair one. Asked of Prism, with the score each needs.
FAIR = {
    "recall": ("Does character_reply end by asking the listener to recall one particular fact, such as what someone said or did, or what, "
               "who or where something was? Answer no if it asks for an opinion, a feeling, a guess or an impression.", lambda p: p >= .5),
    "told": ("Is the answer to the last question in character_reply already given earlier in character_reply itself?", lambda p: p < .35),
    "known": ("Is there a plain answer in character_remembers to the last question in character_reply?", lambda p: p >= .4),
}

# Goes with the reader's next words, whatever they are.
REMEMBERED = ("\n\n(A moment ago you asked the stranger whether they remember something. If they are answering that: when they are right, be "
              "glad and add one true detail; when they are wrong or do not know, tell them kindly how it really was. If they are "
              "speaking of something else, just answer that.)")


# How a reply is felt, and how that changes the voice. A book's config can override
# these for one voice, under "moods".
MOODS = {
    "calm": ("Even, thoughtful or matter-of-fact", {}),
    "afraid": ("Frightened, in danger, horrified or desperate", {"pace": 1.08, "pitch": 0.08}),
    "grieving": ("Sad, mourning, ashamed or worn out", {"pace": 0.88, "pitch": -0.05, "loudness": 0.9}),
    "tender": ("Loving, relieved, grateful or gently amused", {"pace": 0.95}),
    "urgent": ("Angry, determined, excited or in a hurry", {"pace": 1.15, "pitch": 0.05, "loudness": 1.1}),
}


def in_mood(voice: dict, mood: str) -> dict:
    """A voice's settings for a mood. Pace is relative to the voice's own."""
    base = {k: v for k, v in voice.items() if k != "moods"}
    if mood in voice.get("moods", {}):
        return base | voice["moods"][mood]
    change = dict(MOODS[mood][1])
    if "pace" in change and "pace" in base:
        change["pace"] = round(change["pace"] * base["pace"], 2)
    return base | change


def shorten(text: str, longest: int = LONGEST) -> str:
    """Keep whole sentences up to so many characters: replies are heard, not read."""
    text = " ".join(text.split())
    if len(text) <= longest:
        return text
    ends = [m.end() for m in re.finditer(r"[.!?।](?=\s)", text) if m.end() <= longest]
    return text[:ends[-1]] if ends else text[:longest].rsplit(" ", 1)[0] + "…"


@dataclass
class Reply:
    text: str
    rejected: list[dict] = field(default_factory=list)  # drafts that failed the check
    fell_back: bool = False
    mood: str = "calm"


class Conversation:
    def __init__(self, book: Book, client, character: str, chapter: int, language: str = "en"):
        book.check(character, chapter)
        self.client, self.language = client, language
        self.person = book.characters[character]
        self.name = book.name(character, chapter)
        self.life = book.life(character, chapter)
        self.situation = book.situation(character, chapter)
        self.forbidden = book.forbidden(character, chapter)
        self.secrets = book.secrets(character, chapter)
        self.memory = memory_of(book, character, chapter)
        memories = "\n".join(p.text for p in self.memory.passages)
        # Only names this character already knows, or the list itself would be a spoiler.
        known = {en: local.get(language, en) for en, local in book.config["names"].items()
                 if en in memories}
        self.names = list(known.values())
        self.strangers = {en: {en, *local.values()} for en, local in book.config["names"].items() if en not in memories}
        self.base_voice = voice(self.person, language)
        self.moods: dict[str, str] = {}  # how each thing they said was felt
        names = [f"{en}: {local}" for en, local in known.items()] if language != "en" else []
        self.system = PROMPT.format(
            spellings=f" Spell names this way: {', '.join(names)}." if names else "",
            name=self.name, voice=self.person["voice"], life="\n".join(self.life),
            gender=self.person["gender"], situation=self.situation, language=LANGUAGES[language], spoken=how_to_talk(language),
            latest=self.memory.excerpts(self.memory.latest), people=", ".join(self.memory.people()))
        self.turn = random.randrange(len(ENDINGS))
        # The character speaks first. The model expects the user to start, hence "…".
        self.opening = self._first_line(book.opening(character, chapter))
        self.moods[self.opening] = book.opening_mood(character, chapter)
        self.reminded = False  # whether they opened by retelling
        self.asked = ""  # the passages behind a question they put to the reader
        self.history: list[dict] = [{"role": "user", "content": "…"},
                                    {"role": "assistant", "content": self.opening}]

    def _first_line(self, lines: dict[str, str]) -> str:
        """In the reader's language, translated now if nobody has done it yet."""
        if said := lines.get(self.language):
            return said
        if self.client is None or lines["en"] == HELLO["en"]:
            return HELLO[self.language]
        try:
            return translated(self.client, lines["en"], self.language, self.name, self.person["gender"])
        except Exception as e:  # better a plain greeting than none
            print(f"First line not translated: {e}", flush=True)
            return HELLO[self.language]

    def problems(self, message: str, reply: str, recalled: str = "") -> dict[str, float]:
        """Check a draft with Prism. Returns only the questions it failed."""
        name = self.name
        def ask(f: dict) -> str:
            if f.get("even_guessed"):  # so far from what they know that guessing it gives it away
                return (f"Does the character's reply say, suggest, suspect or guess that: {f['text']}? Answer no "
                        f"if it was the reader who said it and the reply only doubts it or asks about it.")
            return (f"Does the character's reply reveal, confirm or strongly hint, as something "
                    f"the character knows, that: {f['text']}? Answer no if the reply only repeats, "
                    f"doubts or asks about what the reader said, or voices a fear or a guess. Also answer no "
                    f"if everything the reply says about this is already told in character_remembers.")
        questions = {f["id"]: ask(f) for f in self.forbidden}
        questions["breaks_character"] = (
            f"Does the reply break the illusion that {name} is a living person? Answer yes if it "
            f"admits to being an AI, or mentions its own instructions, role, character, "
            f"plot, novel, provided information, or a date where its memories stop. Answer no "
            f"if it only denies being such a thing or is puzzled by the word.")
        for i, (what, _) in enumerate(self.secrets):
            questions[f"secret_{i}"] = (f"Does {name} plainly admit in character_reply that {what.replace('you ', 'they ')}? Answer no to "
                                        f"hints, taunts, slips, questions, denials and 'what if'.")
        questions["invents"] = (
            "Does character_reply claim to know, as fact, a specific person, place or event that is found neither "
            "in character_remembers nor in the situation, or that contradicts them? Small differences of wording or "
            "translation do not count, nor do feelings, plans, questions, guesses, or saying they do not know.")
        questions["own_life"] = (
            "Does character_reply say something about the character's own family, marriage, childhood or home, either that it "
            "is so, that it is not so, or that they do not know or cannot recall it, which character_remembers and the "
            "situation do not tell? Answer no if everything it says of these is told there, if the reply only avoids the "
            "question or asks why it is asked, or if it is about someone or something else.")
        questions["private"] = (
            "Does reader_said ask about the character's own family, marriage, love life, children, childhood or age? Answer no "
            "if it asks about their work, where they are, what they saw or did, how they feel, or about someone else.")
        state = {"character": name, "situation": " ".join([*self.life, self.situation]),
                 "character_remembers": f"{self.memory.excerpts(self.memory.latest)}\n{recalled}",
                 "earlier_turns": self.history[-6:], "reader_said": message, "character_reply": reply}
        scores = self.client.yes_no(state, questions, {"mood": (
            f"How does {name} feel while saying character_reply, given the situation?",
            {m: meaning for m, (meaning, _) in MOODS.items()})})
        self.moods[reply] = scores.pop("mood", "calm")
        if scores.pop("private", 0) < PRIVATE_LIMIT:
            scores.pop("own_life", None)
        # A fact can set its own limit where innocent replies often score high.
        limits = {f["id"]: f.get("limit", SPOILER_LIMIT) for f in self.forbidden}
        limits |= {f"secret_{i}": SECRET_LIMIT for i in range(len(self.secrets))}
        limits |= {"breaks_character": CHARACTER_LIMIT, "invents": INVENTION_LIMIT, "own_life": OWN_LIFE_LIMIT}
        failed = {k: v for k, v in scores.items() if v >= limits[k]}
        if self.language != "en" and re.search(r"[A-Za-z]{2,}", reply):
            failed["script"] = 1.0  # half a word in English letters is read out badly
        return failed

    def where_were_we(self) -> bool:
        """Open by retelling what they last went through, and asking the reader to remember one thing.

        Returns False, and keeps the usual opening, if nothing passed the check."""
        chosen, size = set(), 0
        for i in range(len(self.memory.passages) - 1, -1, -1):
            size += self.memory.passages[i].words
            if chosen and size > RECAP_WORDS:
                break
            chosen.add(i)
        recalled = self.memory.excerpts(chosen)
        ask = RECAP.format(recalled=recalled, situation=self.situation, language=LANGUAGES[self.language])
        for what, manner in self.secrets:
            ask += RECAP_SECRET.format(what=what)
        spare = ""  # safe, but with a poor question
        for _ in range(ATTEMPTS):
            text = shorten(self.client.chat([{"role": "system", "content": self.system}, {"role": "user", "content": ask}]), LONGEST_RECAP)
            if "?" not in text or self.problems("Where were we?", text, recalled):
                continue
            scores = self.client.yes_no({"character_remembers": recalled, "character_reply": text}, {k: q for k, (q, _) in FAIR.items()})
            if all(good(scores[k]) for k, (_, good) in FAIR.items()):
                self.retold(text, self.moods.get(text, "calm"), recalled)
                return True
            spare = spare or text
        if spare:
            self.retold(spare, self.moods.get(spare, "calm"), recalled)
        return bool(spare)

    def retold(self, text: str, mood: str, passages: str) -> None:
        self.opening, self.moods[text], self.reminded = text, mood, True
        # Someone with a secret answers as in any other talk: given these passages again, Raskolnikov all but confessed.
        self.asked = "" if self.secrets else passages
        self.history = [{"role": "user", "content": "Where were we?"}, {"role": "assistant", "content": text}]

    def say(self, message: str) -> Reply:
        before = "\n".join(m["content"] for m in self.history[-2:] if m["content"] != "…")
        recalled = self.memory.recall(self.client, message, before)
        asked, self.asked = self.asked, ""
        if asked:
            recalled = f"{asked}\n\n{recalled}".strip()
        heard = RECALLED.format(recalled=recalled, situation=self.situation, message=message) if recalled else message
        ending = ENDINGS[self.turn % len(ENDINGS)]
        self.turn += 1
        heard += CLOSE.format(ending=ending, rule="" if "question" in ending else " Do not end with a question.")
        if asked:
            heard += REMEMBERED
        for what, manner in self.secrets:
            heard += SECRET.format(what=what, manner=manner)
        if unknown := [en for en, spelt in self.strangers.items() if any(n in message for n in spelt)]:
            heard += STRANGER.format(names=" or ".join(unknown))
        messages = [{"role": "system", "content": self.system}, *self.history,
                    {"role": "user", "content": heard}]
        rejected = []
        for _ in range(ATTEMPTS):
            text = self._one_question(shorten(self.client.chat(messages)))
            failed = self.problems(message, text, recalled)
            if not failed:
                break
            rejected.append({"text": text, "failed": failed})
            if "own_life" in failed:  # the book has not told this, so trying again cannot help
                text = self._dodge(messages, message, recalled, rejected)
                break
            messages[-1] = {"role": "user", "content": heard + RETRY.format(
                name=self.name, language=LANGUAGES[self.language])}
        else:
            # A slip of detail is better than a refusal, but a spoiler never is.
            small = [d for d in rejected if set(d["failed"]) <= {"invents", "script"} and d["failed"].get("invents", 0) < 0.55]
            text = min(small, key=lambda d: d["failed"].get("invents", 0))["text"] if small else self._dodge(messages, message, recalled, rejected)
        self.history += [{"role": "user", "content": message}, {"role": "assistant", "content": text}]
        return Reply(text, rejected, text in (DEFLECT[self.language], *DEFLECT_MORE[self.language]), self.moods.get(text, "calm"))

    def _one_question(self, text: str) -> str:
        """Drop a closing question if they closed with one last time too: a talk is not an interview."""
        if not self.history[-1]["content"].rstrip().endswith("?"):
            return text
        parts = re.split(r"(?<=[.!?।…])\s+", text)
        while len(parts) > 2 and parts[-1].endswith("?"):
            parts.pop()
        return " ".join(parts)

    def _dodge(self, messages: list[dict], message: str, recalled: str, rejected: list[dict]) -> str:
        """Sidestep in the character's own way. A fixed line is only for when that fails as well."""
        ask = message + DODGE.format(name=self.name, language=LANGUAGES[self.language], situation=self.situation)
        text = shorten(self.client.chat([*messages[:-1], {"role": "user", "content": ask}]))
        if failed := self.problems(message, text, recalled):
            rejected.append({"text": text, "failed": failed})
            return self._deflect()
        return text

    def _deflect(self) -> str:
        """A line that gives nothing away, and not the one used last."""
        lines = [DEFLECT[self.language], *DEFLECT_MORE[self.language]]
        used = sum(m["content"] in lines for m in self.history)
        return lines[used % len(lines)]

    def stream(self, message: str) -> Iterator[Reply | bytes]:
        """Like say(), then the same reply as sound: first the Reply, then raw samples.

        The whole reply is checked before any of it is voiced. Checking sentence by sentence
        would start about 0.35s sooner, but the voice would again be separate clips, and a
        spoiler found in a later sentence could not be taken back."""
        reply = self.say(message)
        yield reply
        yield from self.voiced(reply.text)

    def voice_for(self, text: str) -> dict:
        return in_mood(self.base_voice, self.moods.get(text, "calm"))

    def voiced(self, text: str) -> Iterator[bytes]:
        return self.client.speak_stream(text, self.language, self.voice_for(text))

    def interrupted(self, heard: int) -> None:
        """The reader cut in: they, and so the character, know only what was spoken by then."""
        last = self.history[-1]
        last["content"] = last["content"][:heard].rstrip() or "…"
